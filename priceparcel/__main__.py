import argparse
import hashlib
import json
import math
import random
from pathlib import Path
from .evaluation import read_csv, write_csv, evaluate, check_gold, identity, FIELDS, REQUIRED

p = argparse.ArgumentParser(description='Price Parcel: оценка и подготовка независимой сверки')
s = p.add_subparsers(dest='command', required=True)
e = s.add_parser('evaluate')
e.add_argument('--gold', required=True)
e.add_argument('--prediction', action='append', required=True, help='method=path.csv; передать оба метода')
e.add_argument('--version', action='append', default=[], help='method=version')
e.add_argument('--out', default='data')
e.add_argument('--strict-contract', action='store_true', help='Проверить точный формат обмена участника 5')
e.add_argument('--final', action='store_true', help='Потребовать подтверждённый эталон и завершённую сверку')
e.add_argument('--dataset', default='config/dataset.json')
e.add_argument('--review-folder')
e.add_argument('--review-source-gold')
e.add_argument('--review-base-gold')
e.add_argument('--review-exclusions')
e.add_argument('--sources')
e.add_argument('--sections')
e.add_argument('--parser-sources')
e.add_argument('--state-db')
r = s.add_parser('review-sample')
r.add_argument('--gold', required=True)
r.add_argument('--out', default='data/review')
r.add_argument('--seed', type=int, default=20261209)
c = s.add_parser('compare-reviews')
c.add_argument('--folder', required=True)
q = s.add_parser('check-gold')
q.add_argument('--gold', required=True)
q.add_argument('--dataset', default='config/dataset.json')
q.add_argument('--out', required=True)
v = s.add_parser('compare-runs')
v.add_argument('--baseline', required=True)
v.add_argument('--resumed', required=True)
v.add_argument('--out', required=True)
v.add_argument('--strict-contract', action='store_true', help='Проверить формат и версии обоих CSV')
k = s.add_parser('check-contract')
k.add_argument('--csv', required=True)
k.add_argument('--kind', required=True, choices=['gold','prediction'])
w = s.add_parser('check-review-completion')
w.add_argument('--folder', required=True)
w.add_argument('--source-gold', required=True)
w.add_argument('--gold', required=True)
w.add_argument('--out', required=True)
a = p.parse_args()
from .store import inputs
inputs(a)
final_evidence = None
if a.command == 'check-review-completion':
    from .review_completion import check_review_completion
    target = Path(a.out)
    if target.exists():
        p.error('Выходной файл существует')
    try:
        result = check_review_completion(a.folder, a.source_gold, a.gold)
    except (ValueError, KeyError, OSError) as error:
        p.error(str(error))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print('Документы сверки согласованы; фактическое участие проверяющих подтверждает координатор.')
    raise SystemExit(0)
if a.command == 'evaluate' and a.final:
    from .final_gate import final_gate
    if not a.review_folder or not a.review_source_gold or not a.sources or not a.sections or not a.parser_sources:
        p.error('--final требует --sources, --sections, --parser-sources, --review-folder и --review-source-gold')
    if len(a.prediction) != 2 or len({item.split('=',1)[0] for item in a.prediction}) != 2:
        p.error('--final требует два разных метода')
    try:
        final_evidence = final_gate(a.gold, a.dataset, a.review_folder, a.review_source_gold,
                                    a.review_base_gold, a.review_exclusions)
        from .handover import inspect_handover, check_section_boundaries
        check_section_boundaries(a.parser_sources, a.sections)
        handover = inspect_handover(a.gold, a.sources, a.dataset, dict(item.split('=',1) for item in a.prediction), state_db_path=a.state_db, sections_path=a.sections)
        if not handover['technical_ready']:
            raise ValueError('Приёмка входных файлов не пройдена: ' + '; '.join(handover['technical_issues']))
        final_evidence['handover'] = handover
        final_evidence['parser_sources_sha256'] = hashlib.sha256(Path(a.parser_sources).read_bytes()).hexdigest()
    except (ValueError, KeyError, OSError) as error:
        p.error(str(error))
    a.strict_contract = True
if a.command == 'check-contract':
    from .contract import check_contract
    try:
        rows = check_contract(a.csv, a.kind)
    except (ValueError, UnicodeError) as error:
        p.error(str(error))
    print(f'Формат корректен: {len(rows)} строк; это не подтверждение ручной проверки.')
    raise SystemExit(0)
if a.command == 'evaluate' and a.strict_contract:
    from .contract import check_contract
    try:
        check_contract(a.gold, 'gold')
        declared = dict(item.split('=',1) for item in a.version)
        for item in a.prediction:
            method, path = item.split('=',1)
            rows = check_contract(path, 'prediction')
            versions_in_file = {row['parser_version'] for row in rows}
            if not declared.get(method) or (rows and versions_in_file != {declared[method]}):
                raise ValueError(f'{method}: --version должна совпадать с parser_version CSV')
    except (ValueError, UnicodeError) as error:
        p.error(str(error))
if a.command in {'check-gold','compare-runs'}:
    target = Path(a.out)
    if target.exists():
        p.error('Выходной файл существует, выберите новый путь')
    if a.command == 'check-gold':
        from .quality import gold_readiness
        result = gold_readiness(read_csv(a.gold),json.loads(Path(a.dataset).read_text()))
        result['gold_sha256'] = hashlib.sha256(Path(a.gold).read_bytes()).hexdigest()
        success = result['ready']
    else:
        from .restart import compare_runs
        if a.strict_contract:
            from .contract import check_contract
            try:
                baseline, resumed = check_contract(a.baseline, 'prediction'), check_contract(a.resumed, 'prediction')
            except (ValueError, UnicodeError) as error:
                p.error(str(error))
        else:
            baseline, resumed = read_csv(a.baseline), read_csv(a.resumed)
        versions = [{(r.get('method',''),r.get('parser_version','')) for r in rows} for rows in (baseline,resumed)]
        if versions[0] and versions[1] and versions[0] != versions[1]:
            p.error('Версии или методы запусков различаются')
        result = compare_runs(baseline,resumed)
        result.update(baseline_sha256=hashlib.sha256(Path(a.baseline).read_bytes()).hexdigest(),
                      resumed_sha256=hashlib.sha256(Path(a.resumed).read_bytes()).hexdigest())
        success = result['passed']
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print(f'Результат сохранён: {target}; статус: {success}')
    raise SystemExit(0 if success else 1)
if a.command == 'compare-reviews':
    from .review import compare_reviews
    print(f'Расхождений: {compare_reviews(a.folder)}; решения нужно заполнить вручную.')
    raise SystemExit(0)
gold = read_csv(a.gold)
check_gold(gold)
out = Path(a.out)
out.mkdir(parents=True, exist_ok=True)
protected = ['review_coord.csv','review_u05.csv','sample_manifest.json'] if a.command == 'review-sample' else ['metrics_by_site.csv','metrics_summary.csv','errors_catalog.csv','evaluation_manifest.json']
if any((out/name).exists() for name in protected):
    p.error('Выходные файлы уже существуют. Выберите новую папку --out, чтобы сохранить историю.')
if a.command == 'review-sample':
    sample = random.Random(a.seed).sample(gold, math.ceil(len(gold)*.25))

    rows = [dict(row_key=hashlib.sha256(json.dumps(identity(g),ensure_ascii=False).encode()).hexdigest(),
        **{k:g[k] for k in ['site_id','split','url','section_name','row_order','raw_text']},
        **{k:'' for k in FIELDS},reviewer='',checked='') for g in sample]
    columns = list(rows[0])
    for name in ['review_coord.csv','review_u05.csv']:
        write_csv(out/name, rows, columns)
    (out/'sample_manifest.json').write_text(json.dumps(dict(seed=a.seed,total=len(gold),sample=len(rows),
        gold_sha256=hashlib.sha256(Path(a.gold).read_bytes()).hexdigest(),
        row_keys=[r['row_key'] for r in rows]),ensure_ascii=False,indent=2))
    print(f'Подготовлены независимые формы: {len(rows)} из {len(gold)}. Они ещё не заполнены.')
else:
    versions = dict(v.split('=',1) for v in a.version)
    metrics, aggregates, errors, exclusions = [], [], [], []
    methods = set()
    for item in a.prediction:
        method,path = item.split('=',1)
        if method in methods:
            p.error('Метод задан дважды')
        methods.add(method)
        m,summ,err,ex = evaluate(gold,read_csv(path),method,versions.get(method,'unversioned'))
        metrics += m; aggregates += summ; errors += err
        exclusions += [dict(row,method=method) for row in ex]
    write_csv(out/'metrics_by_site.csv',metrics,list(metrics[0]))
    write_csv(out/'metrics_summary.csv',aggregates,list(aggregates[0]))
    error_fields = ['error_id','site_id','url','row_order','method','error_type','raw_text',
                    'gold_answer','method_answer','root_cause','import_impact','review_status','parser_version']
    write_csv(out/'errors_catalog.csv',errors,error_fields)
    write_csv(out/'excluded_predictions.csv',exclusions,['method',*REQUIRED,'amount_max','raw_text'])
    manifest = dict(gold_sha256=hashlib.sha256(Path(a.gold).read_bytes()).hexdigest(),
        predictions={item.split('=',1)[0]:hashlib.sha256(Path(item.split('=',1)[1]).read_bytes()).hexdigest() for item in a.prediction},
        matching='same site, URL, section, row_order; lock exact names; remaining similarity >= 0.6 and maximum cardinality; price ignored',
        site_success='exact_row_recall >= 0.8 and exact_row_precision >= 0.9 (working criterion, not import approval)',
        field_denominator='field precision = correct / all predicted rows; field recall = correct / all gold rows; empty valid field values count as values; missed/extra rows reduce recall/precision',
        final_evaluation=a.final,final_evidence=final_evidence,strict_contract=a.strict_contract,methods=sorted(methods),gold_rows=len(gold),excluded=len(exclusions),
        warning='One annotated site/section is not a final independent evaluation. Error reasons require human review.')
    (out/'evaluation_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
    print(f'Оценены методы: {sorted(methods)}; эталон: {len(gold)}; ошибок: {len(errors)}')

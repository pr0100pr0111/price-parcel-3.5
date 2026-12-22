"""Сборка одного каталога для дашборда из выгрузок A/B и оценщика координатора.

PROVISIONAL (без --final): evaluate --strict-contract, без допуска к сдаче.
FINAL (--final): evaluate --final, нужны подтверждённый эталон и сверка 25%.
Перед запуском все входы проверяются на наличие; каталог --out должен быть новым.
"""
import argparse
import csv
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_GOLD = ROOT/'data/gold_standard.csv'
if not DEFAULT_GOLD.is_file():
    DEFAULT_GOLD = ROOT/'reports/coordinator_delivery/review_source_candidate_438.csv'
DEFAULT_SECTIONS = ROOT/'data/sections.csv'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def need(path, label):
    path = Path(path).expanduser().resolve()
    if not path.is_file():
        raise SystemExit(f'Нет файла {label}: {path}')
    return path


def need_directory(path, label):
    path = Path(path).expanduser().resolve()
    if not path.is_dir():
        raise SystemExit(f'Expected directory {label}: {path}')
    return path


def archive_sources(root):
    root = Path(root).expanduser().resolve()
    for name in ['evaluation_sources.csv', 'sources.csv']:
        candidate = root/'data'/name
        if candidate.is_file():
            return candidate
    raise SystemExit(f'Archive has no evaluation_sources.csv or sources.csv: {root}')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', required=True)
    p.add_argument('--predictions-a', required=True)
    p.add_argument('--predictions-b', required=True)
    p.add_argument('--version-a', required=True)
    p.add_argument('--version-b', required=True)
    p.add_argument('--evaluator', required=True, help='каталог, внутри которого лежит priceparcel')
    p.add_argument('--inputs-dir', help='распакованный архив входов; отсюда data/sources.csv')
    p.add_argument('--gold', default=str(DEFAULT_GOLD))
    p.add_argument('--sources', help='Explicit manifest has priority over --inputs-dir')
    p.add_argument('--sections', default=str(DEFAULT_SECTIONS))
    p.add_argument('--dataset', default=str(ROOT / 'config/dataset.json'))
    p.add_argument('--review-source', default=str(ROOT / 'data/review-source-v1.csv'))
    p.add_argument('--review-folder', default=str(ROOT / 'data/review-final-v1'))
    p.add_argument('--review-base-gold')
    p.add_argument('--review-exclusions')
    p.add_argument('--benchmarks', help='CSV замеров (может содержать method)')
    p.add_argument('--restart', help='CSV проверок перезапуска (может содержать method)')
    p.add_argument('--final', action='store_true')
    p.add_argument('--note', default='', help='короткое пояснение к прогону')
    a = p.parse_args()

    out = Path(a.out)
    if out.exists():
        raise SystemExit(f'Каталог уже существует: {out}. Нужен новый --out.')
    evaluator = Path(a.evaluator)
    if not (evaluator / 'priceparcel').is_dir():
        raise SystemExit(f'В --evaluator нет пакета priceparcel: {evaluator}')

    gold = need(a.gold, 'gold')
    pa = need(a.predictions_a, 'predictions A')
    pb = need(a.predictions_b, 'predictions B')
    sources = Path(a.sources).expanduser().resolve() if a.sources else (archive_sources(a.inputs_dir) if a.inputs_dir else None)
    sections = need(a.sections, 'sections')
    dataset = need(a.dataset, 'dataset') if a.final else None
    if a.final:
        if bool(a.review_base_gold) != bool(a.review_exclusions):
            p.error('--review-base-gold and --review-exclusions must be provided together')
        if sources is None:
            p.error('--final requires --sources or --inputs-dir')
        sources = need(sources, 'sources')
        need(a.review_source, 'review-source')
        need_directory(a.review_folder, 'review-folder')

    if a.final and (not a.benchmarks or not a.restart):
        p.error('--final requires --benchmarks and --restart for a complete dashboard')
    for label, path in [('benchmarks', a.benchmarks), ('restart', a.restart)]:
        if path:
            need(path, label)

    cmd = [
        sys.executable, '-m', 'priceparcel', 'evaluate',
        '--gold', str(gold.resolve()), '--out', str(out.resolve()),
        '--prediction', 'regex=' + str(pa.resolve()),
        '--prediction', 'html=' + str(pb.resolve()),
        '--version', 'regex=' + a.version_a, '--version', 'html=' + a.version_b,
    ]
    if a.final:
        cmd += [
            '--final', '--dataset', str(Path(dataset).resolve()),
            '--sources', str(Path(sources).resolve()),
            '--sections', str(Path(sections).resolve()),
            '--review-source-gold', str(Path(a.review_source).resolve()),
            '--review-folder', str(Path(a.review_folder).resolve()),
        ]
        if a.review_base_gold:
            cmd += ['--review-base-gold', str(need(a.review_base_gold, 'review-base-gold')),
                    '--review-exclusions', str(need(a.review_exclusions, 'review-exclusions'))]
    else:
        cmd += ['--strict-contract']

    env = dict(os.environ)
    old = env.get('PYTHONPATH', '')
    env['PYTHONPATH'] = str(evaluator.resolve()) + (os.pathsep + old if old else '')
    # запускаем не из корня проекта: там лежит свой старый priceparcel
    with tempfile.TemporaryDirectory(prefix='priceparcel-eval-') as work:
        result = subprocess.run(cmd, cwd=work, env=env)
    if result.returncode != 0:
        raise SystemExit(f'evaluate вернул {result.returncode}; каталог {out} не считается готовым')

    for label, path, name in [('benchmarks', a.benchmarks, 'benchmarks.csv'),
                              ('restart', a.restart, 'restart_checks.csv')]:
        if path:
            shutil.copyfile(need(path, label), out / name)

    # эталон кладём рядом, чтобы дашборд читал эксперимент целиком
    shutil.copyfile(gold, out / 'gold_standard.csv')

    manifest_path = out / 'evaluation_manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    build = {
        'mode': 'FINAL' if a.final else 'PROVISIONAL',
        'note': a.note,
        'built_at': datetime.now().isoformat(timespec='seconds'),
        'evaluator': str(evaluator.resolve()),
        'gold_sha256': sha(gold),
        'predictions': {'regex': sha(pa), 'html': sha(pb)},
        'sections_sha256': sha(sections),
        'sources_sha256': sha(sources) if sources and Path(sources).is_file() else '',
        'versions': {'regex': a.version_a, 'html': a.version_b},
        'evaluation': {
            'final_evaluation': bool(manifest.get('final_evaluation')),
            'methods': manifest.get('methods'),
            'gold_rows': manifest.get('gold_rows'),
        },
        'benchmarks_sha256': sha(out / 'benchmarks.csv') if (out / 'benchmarks.csv').exists() else '',
        'restart_sha256': sha(out / 'restart_checks.csv') if (out / 'restart_checks.csv').exists() else '',
    }
    (out / 'build_manifest.json').write_text(json.dumps(build, ensure_ascii=False, indent=2), encoding='utf-8')
    if not a.final:
        (out / 'PROVISIONAL.txt').write_text(
            'PROVISIONAL: evaluate --strict-contract без --final.\n'
            'Это не финальные метрики и не допуск к сдаче.\n', encoding='utf-8')
    print(f'Готово: {out} | mode={build["mode"]}')
    print('Дальше: python run_app.py --data-dir', out)


if __name__ == '__main__':
    main()

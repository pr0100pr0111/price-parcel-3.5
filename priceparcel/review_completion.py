"""Bind independent review evidence to an immutable snapshot and its reconciled gold."""
from collections import Counter
import csv
import hashlib
import json
import math
from pathlib import Path
import random
from .evaluation import FIELDS, check_gold, identity, read_csv
from .restart import signature
from .review import inspect_review_forms


def row_key(row):
    return hashlib.sha256(json.dumps(identity(row), ensure_ascii=False).encode()).hexdigest()


def check_review_completion(folder, source_gold, final_gold):
    folder = Path(folder)
    source = read_csv(source_gold)
    final = read_csv(final_gold)
    check_gold(source)
    check_gold(final)
    result = inspect_review_forms(folder)
    manifest = result['manifest']
    source_hash = hashlib.sha256(Path(source_gold).read_bytes()).hexdigest()
    if manifest['gold_sha256'] != source_hash:
        raise ValueError('Хэш исходного эталона не совпадает с выборкой сверки')
    expected_count = math.ceil(len(source) * .25)
    keys = manifest['row_keys']
    if manifest.get('total') != len(source) or manifest.get('sample') != expected_count or len(keys) != expected_count or len(set(keys)) != expected_count:
        raise ValueError('Выборка должна содержать ceil(25%) исходного эталона без дублей')
    selected = random.Random(manifest['seed']).sample(source, expected_count)
    if [row_key(r) for r in selected] != keys:
        raise ValueError('Выборка не воспроизводится по исходному эталону и seed')
    by_key = {row_key(row): row for row in source}
    forms = result['forms']
    for key in keys:
        for form in forms:
            if any(form[key].get(k, '') != by_key[key].get(k, '') for k in ['site_id','url','section_name','row_order','raw_text']):
                raise ValueError('Изменены исходные локаторы или текст в форме сверки')
    required = {(r['row_key'], r['field']): r for r in result['diffs']}
    resolutions = {}
    path = folder / 'reconciliation_pending.csv'
    if required:
        if not path.exists():
            raise ValueError('Нет журнала решений по расхождениям')
        with path.open(encoding='utf-8-sig', newline='') as stream:
            rows = list(csv.DictReader(stream))
        for row in rows:
            key = row.get('row_key'), row.get('field')
            if key not in required or key in resolutions:
                raise ValueError('Журнал решений содержит лишние или повторные поля')
            original = required[key]
            if any(row.get(k) != original[k] for k in ['reviewer1_value','reviewer2_value']):
                raise ValueError('В журнале изменены первоначальные ответы проверяющих')
            if 'final_value' not in row or not row.get('resolution_reason', '').strip():
                raise ValueError('Заполните final_value и причину решения; пустое итоговое значение допустимо')
            resolutions[key] = row['final_value']
        if set(resolutions) != set(required):
            raise ValueError('Не все расхождения разрешены')
    elif path.exists():
        with path.open(encoding='utf-8-sig', newline='') as stream:
            if list(csv.DictReader(stream)):
                raise ValueError('Журнал содержит расхождения, которых больше нет в формах')
    expected_rows = []
    for original in source:
        row = dict(original)
        key = row_key(row)
        if key in keys:
            for field in FIELDS:
                row[field] = resolutions.get((key, field), forms[0][key].get(field, ''))
        expected_rows.append(row)
    check_gold(expected_rows)
    if Counter(signature(r) for r in expected_rows) != Counter(signature(r) for r in final):
        raise ValueError('Итоговый эталон не соответствует ответам сверки и журналу решений; есть неподтверждённые изменения')
    return dict(passed=True, source_gold_sha256=source_hash,
                final_gold_sha256=hashlib.sha256(Path(final_gold).read_bytes()).hexdigest(),
                source_rows=len(source), reviewed_rows=len(keys), reviewers=result['reviewers'],
                disagreements=len(required), resolutions=len(resolutions),
                field_agreement=result['agreements']/(len(keys)*len(FIELDS)),
                evidence_sha256={name: hashlib.sha256((folder/name).read_bytes()).hexdigest() for name in ['sample_manifest.json','review_coord.csv','review_u05.csv','reconciliation_pending.csv'] if (folder/name).exists()},
                note='Проверена связность документов. Фактическую независимость и участие людей подтверждает координатор.')


def check_review_projection(folder, source_gold, base_gold, final_gold, exclusions):
    """Verify a documented, exact subset of an already reviewed and reconciled gold file."""
    proof = check_review_completion(folder, source_gold, base_gold)
    base = read_csv(base_gold)
    final = read_csv(final_gold)
    removed = read_csv(exclusions)
    check_gold(final)
    check_gold(removed)
    base_by_key = {row_key(row): row for row in base}
    final_by_key = {row_key(row): row for row in final}
    removed_by_key = {row_key(row): row for row in removed}
    if not removed or not final or set(final_by_key) & set(removed_by_key):
        raise ValueError('Подмножество и исключения должны быть непустыми и не пересекаться')
    if set(final_by_key) | set(removed_by_key) != set(base_by_key):
        raise ValueError('Подмножество и исключения не покрывают исходный эталон')
    if any(row != base_by_key[key] for key, row in {**final_by_key, **removed_by_key}.items()):
        raise ValueError('Содержимое или статус строк подмножества изменён после сверки')
    manifest = json.loads((Path(folder) / 'sample_manifest.json').read_text(encoding='utf-8'))
    retained = [key for key in manifest['row_keys'] if key in final_by_key]
    if len(retained) < math.ceil(len(final) * .25):
        raise ValueError('В подмножестве проверено менее 25% строк')
    retained_set = set(retained)
    retained_disagreements = [row for row in inspect_review_forms(folder)['diffs']
                              if row['row_key'] in retained_set]
    field_comparisons = len(retained) * len(FIELDS)
    return {**proof, 'final_gold_sha256': hashlib.sha256(Path(final_gold).read_bytes()).hexdigest(),
            'base_gold_sha256': hashlib.sha256(Path(base_gold).read_bytes()).hexdigest(),
            'exclusions_sha256': hashlib.sha256(Path(exclusions).read_bytes()).hexdigest(),
            'base_rows': len(base), 'excluded_rows': len(removed), 'final_rows': len(final),
            'reviewed_rows': len(retained), 'retained_row_keys': retained,
            'base_disagreements': proof['disagreements'],
            'disagreements': len(retained_disagreements), 'resolutions': len(retained_disagreements),
            'field_agreement': (field_comparisons - len(retained_disagreements)) / field_comparisons,
            'note': 'Проверено подмножество исходной выборки; исключения и историю просмотра holdout необходимо раскрыть.'}

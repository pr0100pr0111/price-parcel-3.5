"""Validate the team CSV exchange contract, without changing submitted data."""
import csv
from pathlib import Path
from .evaluation import validate, check_gold

COMMON = ['site_id', 'split', 'url', 'section_name', 'row_order', 'service_name',
          'price_type', 'amount', 'amount_max', 'currency', 'unit', 'condition', 'raw_text']
GOLD = COMMON + ['labeled_by', 'annotation_status']
PREDICTION = COMMON + ['parser_version']


def check_contract(path, kind):
    if kind not in {'gold', 'prediction'}:
        raise ValueError('kind должен быть gold или prediction')
    payload = Path(path).read_bytes()
    if payload.startswith(b'\xef\xbb\xbf'):
        raise ValueError('CSV должен быть UTF-8 без BOM')
    content = payload.decode('utf-8')
    import io
    reader = csv.DictReader(io.StringIO(content, newline=''), delimiter=',')
    expected = GOLD if kind == 'gold' else PREDICTION
    if reader.fieldnames != expected:
        raise ValueError(f'Неверные колонки или их порядок; ожидается {expected}')
    rows = list(reader)
    versions = set()
    for i, row in enumerate(rows, 2):
        if None in row or any(v is None for v in row.values()):
            raise ValueError(f'Строка {i}: неверное число ячеек')
        problems = [p for p in validate(row) if p != 'suspicious_amount']
        if not all(row[k].strip() for k in ['site_id', 'section_name', 'raw_text']):
            problems.append('source_metadata_required')
        if row['split'] not in {'train', 'holdout'} or not row['row_order'].isdigit() or int(row['row_order']) < 1:
            problems.append('source_locator')
        if kind == 'gold' and not all(row[k].strip() for k in ['labeled_by', 'annotation_status']):
            problems.append('annotation_metadata_required')
        if kind == 'prediction':
            if not row['parser_version'].strip():
                problems.append('parser_version_required')
            versions.add(row['parser_version'])
        if problems:
            raise ValueError(f'Строка {i}: {problems}')
    if len(versions) > 1:
        raise ValueError('В одном файле смешаны версии парсера')
    if kind == 'gold':
        check_gold(rows)
    return rows

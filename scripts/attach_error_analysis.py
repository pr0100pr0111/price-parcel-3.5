"""Attach previously documented analyses to identical errors in an evaluation."""
import argparse
import csv
import hashlib
import json
from pathlib import Path


def read(path):
    with path.open(encoding='utf-8', newline='') as stream:
        return list(csv.DictReader(stream))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evaluation', required=True, type=Path)
    parser.add_argument('--analyses', required=True, type=Path)
    args = parser.parse_args()
    import sys
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    from priceparcel.store import inputs
    inputs(args)
    folder = args.evaluation
    source = folder / 'errors_catalog.csv'
    raw = folder / 'errors_catalog_raw.csv'
    if raw.exists():
        parser.error('Analysis already attached; preserve the raw catalog and select a fresh evaluation')
    rows = read(source)
    analyses = read(args.analyses)
    by_id = {row['error_id']: row for row in rows}
    if len(by_id) != len(rows):
        raise ValueError('Duplicate error identifiers')
    comparison_fields = ['site_id', 'url', 'row_order', 'method', 'error_type',
                         'raw_text', 'gold_answer', 'method_answer', 'parser_version']
    if len({item['error_id'] for item in analyses}) != len(analyses):
        raise ValueError('Duplicate analyses')
    for item in analyses:
        row = by_id.get(item['error_id'])
        if row is None or any(row[field] != item[field] for field in comparison_fields):
            raise ValueError('Analysis does not match the evaluated error: ' + item['error_id'])
        if not item['root_cause'].strip() or not item['import_impact'].strip():
            raise ValueError('Analysis is missing cause or impact: ' + item['error_id'])
        row['root_cause'] = item['root_cause']
        row['import_impact'] = item['import_impact']
        row['review_status'] = 'source_analyzed'
    raw.write_bytes(source.read_bytes())
    with source.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys(), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    manifest_path = folder / 'evaluation_manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    manifest['artifact_sha256'] = {name: sha(folder / name) for name in
                                   ['metrics_by_site.csv', 'metrics_summary.csv', 'errors_catalog.csv']}
    manifest['error_analysis'] = {'analyses_sha256': sha(args.analyses), 'raw_catalog_sha256': sha(raw),
                                  'analyzed_records': len(analyses),
                                  'note': 'Причины проанализированы по исходнику и коду; не являются человеческой проверкой ошибок.'}
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'Attached {len(analyses)} source analyses; raw catalog preserved')


if __name__ == '__main__':
    main()

import argparse
import csv
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--benchmark-output', type=Path, required=True)
    parser.add_argument('--restart-output', type=Path, required=True)
    args = parser.parse_args()
    results = json.loads((args.input / 'comparisons.json').read_text(encoding='utf-8'))
    benchmark = list(csv.DictReader((args.input / 'benchmarks.csv').open(encoding='utf-8', newline='')))
    benchmarks, restarts = [], []
    method_names = {'A': 'regex', 'B': 'html'}
    for row in benchmark:
        method = row['method']
        volume = int(row['pages'])
        benchmarks.append(dict(method=method_names[method], parser_version=row['version'],
            volume_pages=volume, mode=row['workers'] + ' proc', workers=row['workers'],
            repeats=row['repeats'], seconds=row['wall_seconds_median'],
            peak_rss_mib=row['peak_rss_mib_max'], pages_per_sec=row['pages_per_second_median'],
            rows=row['rows'], empty_pages=row['empty_pages'], errors=row['errors'],
            dataset=row['dataset'], pages_with_prices=row['pages_with_prices']))
    for method, groups in results['comparisons'].items():
        for volume, entries in groups.items():
            entry = entries[0]
            if not all(x['byte_identical_in_order'] and not x['missing_rows'] and not x['extra_rows'] for x in entries):
                raise ValueError(f'Несовпадение результатов {method} {volume}')
            version = next(x['version'] for x in benchmark if x['method'] == method and x['pages'] == volume)
            restarts.append(dict(method=method_names[method], parser_version=version, volume_pages=volume,
                mode='sequential_vs_parallel', losses=0, extra_rows=0,
                duplicate_keys=entry['duplicate_keys'], added_duplicate_keys=0, identical=True,
                rows=entry['rows'], initial_errors=entry['errors'], note='Сравнение с исходным результатом метода.'))
        for mode, field in [('sigkill', 'sigkill'), ('missing_file', 'missing_file')]:
            recovery = results['recovery'][method][field]
            entry = recovery['comparison']
            if not entry['byte_identical_in_order'] or entry['missing_rows'] or entry['extra_rows']:
                raise ValueError(f'Несовпадение после восстановления {method} {mode}')
            version = next(x['version'] for x in benchmark if x['method'] == method)
            initial = results['comparisons'][method]['40'][0]
            restarts.append(dict(method=method_names[method], parser_version=version, volume_pages=40,
                mode=mode, losses=entry['missing_rows'], extra_rows=entry['extra_rows'],
                duplicate_keys=entry['duplicate_keys'], added_duplicate_keys=entry['duplicate_keys'] - initial['duplicate_keys'],
                identical=entry['byte_identical_in_order'], rows=entry['rows'], initial_errors=initial['errors'],
                note='Результат после продолжения сравнен с непрерывным запуском.'))
    for path, rows in ((args.benchmark_output, benchmarks), (args.restart_output, restarts)):
        with path.open('w', encoding='utf-8', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)


if __name__ == '__main__':
    main()

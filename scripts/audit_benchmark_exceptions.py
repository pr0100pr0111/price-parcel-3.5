"""Экспорт проблем исходного измерения без изменения прогнозов и метрик."""
import csv
import io
import json
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0,str(ROOT))
from priceparcel.store import export
EVIDENCE = export() / 'reports/benchmark-a143/evidence.zip'
OUT = ROOT / 'local_data/benchmark-a143/exceptions'
KEY = ('site_id', 'split', 'url', 'section_name', 'row_order', 'service_name')


def write_csv(path, fields, rows):
    with path.open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(rows)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with ZipFile(EVIDENCE) as archive:
        predictions = list(csv.DictReader(io.TextIOWrapper(
            archive.open('A-320-w1-r3/predictions.csv'), encoding='utf-8', newline='')))
        counts = Counter(tuple(row[k] for k in KEY) for row in predictions)
        conflicts = [row for row in predictions if counts[tuple(row[k] for k in KEY)] > 1]
        write_csv(OUT / 'a_duplicate_key_rows.csv', list(predictions[0]), conflicts)
        events = [json.loads(line) for line in archive.read('B-320-w1-r3/run.jsonl').splitlines()]
        errors = [event for event in events if event['event'] == 'page_error']
        empty = [event for event in events if event['event'] == 'saved' and event['rows'] == 0]
        write_csv(OUT / 'b_page_errors.csv', ['position', 'url', 'error'], errors)
        write_csv(OUT / 'b_empty_sections.csv', ['position', 'url', 'rows'], empty)
        result = {'source': 'reports/benchmark-a143/evidence.zip',
                  'run_a': 'A-320-w1-r3', 'run_b': 'B-320-w1-r3',
                  'a_rows': len(predictions), 'a_duplicate_extra_rows': len(predictions)-len(counts),
                  'a_duplicate_key_groups': sum(n > 1 for n in counts.values()),
                  'a_rows_requiring_review': len(conflicts), 'b_page_errors': len(errors),
                  'b_empty_sections': len(empty),
                  'interpretation': 'Конфликтующие строки не удалены: каждая группа требует проверки. Ошибки и пустые разделы не считаются успешно извлечёнными.'}
        (OUT / 'summary.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
        print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()

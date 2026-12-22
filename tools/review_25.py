"""Подготовка независимой сверки 25% и подсказки, что открыть.

Команды:
  python tools/review_25.py check
  python tools/review_25.py prepare
  python tools/review_25.py lookup data/review-final-v1

prepare снимает data/review-source-v1.csv и вызывает review-sample.
lookup раскладывает строки формы по страницам: какой HTML открыть и где раздел.
"""
import argparse
import csv
import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GOLD = ROOT / 'data/gold_standard.csv'
SNAPSHOT = ROOT / 'data/review-source-v1.csv'
SAMPLE = ROOT / 'data/review-final-v1'
SOURCES = ROOT / 'data/sources.csv'
SECTIONS = ROOT / 'data/sections.csv'
LABELERS = {'u01', 'u02', 'u03', 'u04', 'u05'}


def read_csv(path):
    with Path(path).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def unconfirmed(gold):
    return [r for r in gold
            if r['annotation_status'] != 'confirmed' or r['labeled_by'] not in LABELERS]


def cmd_check(args):
    gold = read_csv(args.gold)
    bad = unconfirmed(gold)
    print('строк:', len(gold), '| confirmed:', len(gold) - len(bad), '| не подтверждено:', len(bad))
    if bad:
        print('Снимок делать нельзя. Сначала подтвердить:')
        for r in bad[:20]:
            print('  %s | %s | строка %s | %s' % (
                r['site_id'], r['section_name'][:40], r['row_order'], r['service_name'][:40]))
        if len(bad) > 20:
            print('  ... ещё', len(bad) - 20)
        return 1
    print('Все строки подтверждены. Дальше: python tools/review_25.py prepare')
    return 0


def cmd_prepare(args):
    gold_path = Path(args.gold)
    gold = read_csv(gold_path)
    bad = unconfirmed(gold)
    if bad:
        print('Нельзя: не подтверждено строк:', len(bad))
        return 1
    data = gold_path.read_bytes()
    snapshot = Path(args.snapshot)
    if snapshot.exists():
        if snapshot.read_bytes() != data:
            print('Снимок уже есть и отличается от текущего эталона:', snapshot)
            print('Сверка идёт с зафиксированной версией, новый снимок не делаем.')
            return 1
        print('Снимок уже есть и совпадает:', snapshot)
    else:
        snapshot.write_bytes(data)
        print('Снимок эталона сохранён:', snapshot)
        print('sha256:', hashlib.sha256(data).hexdigest())
    out = Path(args.out)
    if (out / 'sample_manifest.json').exists():
        print('Выборка уже есть:', out)
        return 0
    cmd = [sys.executable, '-m', 'priceparcel', 'review-sample',
           '--gold', str(snapshot), '--out', str(out)]
    return subprocess.run(cmd, cwd=str(ROOT)).returncode


def cmd_lookup(args):
    folder = Path(args.folder)
    form = None
    for name in ('review_u05.csv', 'review_coord.csv'):
        path = folder / name
        if path.exists():
            form = read_csv(path)
            break
    if not form:
        print('Нет формы review_u05.csv или review_coord.csv в', folder)
        return 1

    pages = {}
    for r in read_csv(args.sources):
        url = r['url'].rstrip('/')
        if r.get('status') == 'downloaded' or r.get('archive_path'):
            pages[(r['site_id'], url)] = r
    locators = {}
    for s in read_csv(args.sections):
        locators[(s['site_id'], s['url'].rstrip('/'), s['section_name'])] = s.get('section_locator', '')

    rows = []
    no_page = 0
    no_section = 0
    for r in form:
        key_url = (r['site_id'], r['url'].rstrip('/'))
        page = pages.get(key_url)
        if not page or not page.get('archive_path'):
            no_page += 1
            archive_path = ''
        else:
            archive_path = page['archive_path']
        locator = locators.get((r['site_id'], r['url'].rstrip('/'), r['section_name']), '')
        if not locator:
            no_section += 1
        rows.append({
            'row_key': r['row_key'],
            'site_id': r['site_id'],
            'url': r['url'],
            'section_name': r['section_name'],
            'row_order': r['row_order'],
            'raw_text': r['raw_text'],
            'archive_path': archive_path,
            'section_locator': locator,
        })
    rows.sort(key=lambda r: (r['site_id'], r['url'], r['section_name'],
                             int(r['row_order']) if r['row_order'].isdigit() else 0))
    dest = folder / 'lookup.csv'
    with dest.open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print('строк в выборке:', len(rows), '| страниц:', len({(r['site_id'], r['url']) for r in rows}))
    print('записан', dest)
    if no_page:
        print('нет HTML в sources.csv для строк:', no_page)
    if no_section:
        print('нет section_locator в sections.csv для строк:', no_section)
    return 0


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='cmd', required=True)
    for name in ('check', 'prepare'):
        q = sub.add_parser(name)
        q.add_argument('--gold', default=str(GOLD))
        q.add_argument('--snapshot', default=str(SNAPSHOT))
        q.add_argument('--out', default=str(SAMPLE))
    q = sub.add_parser('lookup')
    q.add_argument('folder')
    q.add_argument('--sources', default=str(SOURCES))
    q.add_argument('--sections', default=str(SECTIONS))
    args = p.parse_args()
    if args.cmd == 'check':
        return cmd_check(args)
    if args.cmd == 'prepare':
        return cmd_prepare(args)
    return cmd_lookup(args)


if __name__ == '__main__':
    raise SystemExit(main())

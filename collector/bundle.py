"""Build and audit the extended candidate manifest offline."""
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from bs4 import BeautifulSoup
from collector.expand import OUT, PILOT
from collector.evidence import EXTRA

RULES = {
    'iskra': ('table', 'tr', 1),
    'fixit': ('.price-grid', '.price-card', 0),
    'chinilkin': ('.repairs-grid', '.repair-item', 0),
    'okkazan': ('body', '.item-works__row', 0),
    'ekc': ('.ekc-price-accordion__list', '.ekc-price-accordion__row', 0),
    'redevice': ('.price-table', '.price-table-item', 0),
    'dilaxy': ('ul.hm-repairs', 'li.hm-repair', 0),
    'pedant': ('body', '.block__service .service', 0),
    'tvoy_servis': ('table.ffv3-table', 'tbody tr', 0),
    'gostsc': ('table.table-striped', 'tr', 1),
    'usbshop44': ('table', 'tr', 1),
}
BASE = {r['site_id']: r for r in reversed(PILOT)}
DEST = Path('reports/expanded')
DEST.mkdir(exist_ok=True)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def save(name, rows):
    with (DEST / name).open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def clean(node):
    return ' '.join(node.get_text(' ', strip=True).split())


def section(soup, loc):
    root = soup.select(loc['root'])[loc['index']]
    return [clean(x) for x in root.select(loc['rows'])[loc['start']:loc['end']]]


def candidate(site, soup):
    title = soup.h1 or soup.title
    if not title or not re.search('телефон|смартфон|планшет|iphone|ipad|айфон', clean(title), re.I):
        return
    if site in RULES:
        root, rows, start = RULES[site]
    else:
        loc = json.loads(BASE[site]['section_locator'])
        root, rows, start = loc['root'], loc['rows'], loc['start']
    for i, node in enumerate(soup.select(root)):
        texts = [clean(x) for x in node.select(rows)[start:]]
        if sum(bool(re.search(r'\d[\d ]*\d\d', t)) for t in texts) >= 2:
            loc = dict(root=root, index=i, rows=rows, start=start, end=None)
            return clean(title), loc, texts


def main():
    pages, owners, rejected = [], [], []
    cfg = json.loads(Path('config/dataset.json').read_text())
    enc = {p['page_id']: p['encoding'] for p in cfg['pages']}
    registry = {r['site_id']: r for r in csv.DictReader(open('reports/u02_owners.csv', encoding='utf-8-sig'))}
    for r in PILOT:
        raw = Path(r['archive_path']).read_bytes()
        assert sha(raw) == r['sha256']
        soup = BeautifulSoup(raw.decode(enc[r['page_id']]), 'html.parser')
        texts = section(soup, json.loads(r['section_locator']))
        assert len(texts) == int(r['rows'])
        pages.append(r | dict(stage='pilot', encoding=enc[r['page_id']], text_sha256=sha('\n'.join(texts).encode())))
    seen = {r['sha256'] for r in pages}
    for site in sorted(set(registry) | set(EXTRA)):
        folder = OUT / site
        info = json.loads((folder / 'source.json').read_text())
        source = folder / 'source.html'
        owner = registry.get(site, dict(site_id=site, split='unassigned', identity='', inn='',
                                        evidence='Новый сайт', source=info['url'], limitation='Не проверено'))
        text = ''
        if 'file' in info:
            raw = source.read_bytes()
            assert sha(raw) == info['sha256']
            text = clean(BeautifulSoup(raw, 'html.parser'))
        matches = re.findall(r'\bИНН\s*[:№]?\s*(\d{10,12})\b', text, re.I)
        owners.append(owner | dict(snapshot=str(source) if text else '', snapshot_url=info['url'],
                     sha256=info.get('sha256',''), mentions=' '.join(sorted(set(matches))),
                     inn_in_snapshot=bool(owner['inn'] and owner['inn'] in matches)))
        log = folder / 'requests.jsonl'
        records = [json.loads(x) for x in log.read_text().splitlines()] if log.exists() else []
        if site in EXTRA:
            records.append(info)
        for rec in records:
            if 'file' not in rec:
                continue
            path = folder / rec['file']
            raw = path.read_bytes()
            assert sha(raw) == rec['sha256']
            soup = BeautifulSoup(raw, 'html.parser')
            result = candidate(site, soup)
            if not result or sha(raw) in seen:
                rejected.append(dict(site_id=site, url=rec['url'], path=str(path),
                                     reason='duplicate' if sha(raw) in seen else 'review'))
                continue
            seen.add(sha(raw))
            title, locator, texts = result
            pages.append(dict(page_id=site+'_'+path.stem, site_id=site, split=owner['split'],
                              url=rec['url'], section_name=title, section_locator=json.dumps(locator, ensure_ascii=False),
                              archive_path=str(path), bytes=len(raw), sha256=sha(raw), rows=len(texts),
                              first=texts[0], last=texts[-1], stage='candidate', encoding=soup.original_encoding,
                              text_sha256=sha('\n'.join(texts).encode())))
    for key in ('page_id','url','sha256'):
        assert len({r[key] for r in pages}) == len(pages), key
    save('manifest.csv', pages)
    save('owners.csv', owners)
    save('excluded.csv', rejected)
    for r in pages:
        r['host'] = urlsplit(r['url']).hostname
        r['inn'] = registry.get(r['site_id'], {}).get('inn')
    def overlap(key):
        def values(split):
            return {r[key] for r in pages if r['split'] == split and r[key]}
        return sorted(values('train') & values('holdout'))
    stats = dict(pages=len(pages), sites=len(set(r['site_id'] for r in pages)),
                 counts=Counter(r['site_id'] for r in pages), splits=Counter(r['split'] for r in pages),
                 excluded=len(rejected), distinct_sections=len({r['text_sha256'] for r in pages}),
                 overlap={k: overlap(k) for k in ('site_id','host','inn','sha256','text_sha256')},
                 ownership_verified=False)
    (DEST / 'audit.json').write_text(json.dumps(stats, indent=2)+'\n')
    print(stats)


if __name__ == '__main__':
    main()

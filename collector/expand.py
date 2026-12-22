"""Collect same-host price candidates separately from the frozen pilot."""
import csv
import hashlib
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import requests
from bs4 import BeautifulSoup

OUT = Path('staging/batch')
PILOT = list(csv.DictReader(open('reports/u02_manifest.csv', encoding='utf-8-sig')))
TARGET = re.compile('phone|telefon|planshet|smartfon|tablet|ipad', re.I)


def links(raw, base):
    soup = BeautifulSoup(raw, 'html.parser')
    for a in soup.select('a[href]'):
        p = urlsplit(urljoin(base, a['href']))
        if (p.netloc == urlsplit(base).netloc and p.scheme == 'https' and
                TARGET.search(p.path) and not p.query and not re.search(
                    'blog|news|stat[iy]|cart|login|delete|logout|\\.(jpg|pdf|png)$', p.path, re.I)):
            yield p._replace(fragment='').geturl()


def collect(row):
    site = row['site_id']
    folder = OUT / site
    folder.mkdir(parents=True, exist_ok=True)
    log = folder / 'requests.jsonl'
    done = {r['url'] for r in PILOT}
    if log.exists():
        for line in log.read_text().splitlines():
            item = json.loads(line)
            if 'sha256' in item:
                assert hashlib.sha256((folder / item['file']).read_bytes()).hexdigest() == item['sha256']
            done.add(item['url'])
    queue = dict.fromkeys(links(Path(row['archive_path']).read_bytes(), row['url']), row['url'])
    with requests.Session() as session, log.open('a') as f:
        for i, (url, parent) in enumerate(list(queue.items())[:int(sys.argv[1])]):
            if url in done:
                continue
            time.sleep(1)
            item = dict(url=url, parent=parent, at=datetime.now(timezone.utc).isoformat())
            try:
                resp = session.get(url, timeout=12, allow_redirects=False)
                item.update(status=resp.status_code, mime=resp.headers.get('Content-Type',''))
                if resp.status_code == 200 and 'html' in item['mime'].lower():
                    raw = resp.content
                    name = hashlib.sha256(url.encode()).hexdigest()[:16] + '.html'
                    (folder / name).write_bytes(raw)
                    item.update(file=name, sha256=hashlib.sha256(raw).hexdigest(), size=len(raw))
            except requests.RequestException as exc:
                item.update(error=str(exc))
            print(json.dumps(item, ensure_ascii=False), file=f, flush=True)
            if item.get('status') in (403, 429):
                break


if __name__ == '__main__':
    with ThreadPoolExecutor(10) as pool:
        list(pool.map(collect, [r for r in PILOT if r['page_id'] == r['site_id']]))

"""Compare identifiers published in saved evaluation HTML; report evidence, not ownership verdicts."""
import argparse
import csv
import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0,str(ROOT))
from priceparcel.store import export
ROOT = export()
PHONE = re.compile(r'(?<!\d)(?:\+7|8)[\s(.-]*\d{3}[\s).\-]*\d{3}[\s.\-]*\d{2}[\s.\-]*\d{2}(?!\d)')
EMAIL = re.compile(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}')
INN = re.compile(r'(?:ИНН|инн)\s*[:№]?\s*(\d{10}(?:\d{2})?)')

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    if args.out.exists():
        parser.error('Choose a new output file')
    with (ROOT / 'data/evaluation_sources.csv').open(encoding='utf-8', newline='') as stream:
        sources = list(csv.DictReader(stream))
    sites = {}
    for source in sources:
        path = ROOT / source['archive_path']
        payload = path.read_bytes()
        digest = hashlib.sha256(payload).hexdigest()
        if digest != source['sha256']:
            raise ValueError(f'HTML hash mismatch: {path}')
        soup = BeautifulSoup(payload, 'html.parser')
        for node in soup(['script', 'style', 'noscript']):
            node.decompose()
        body = ' '.join(soup.stripped_strings)
        site = sites.setdefault(source['site_id'], {'split': source['split'], 'html': {}, 'phones': set(), 'emails': set(), 'inns': set()})
        if site['split'] != source['split']:
            raise ValueError(f'Split mismatch for {source["site_id"]}')
        site['html'][source['archive_path']] = digest
        site['phones'].update('7' + re.sub(r'\D', '', m.group())[-10:] for m in PHONE.finditer(body))
        site['emails'].update(m.lower() for m in EMAIL.findall(body))
        site['inns'].update(INN.findall(body))
    shared = {}
    for field in ('phones', 'emails', 'inns'):
        indexes = defaultdict(list)
        for site_id, site in sites.items():
            for value in site[field]:
                indexes[value].append({'site_id': site_id, 'split': site['split']})
        shared[field] = {value: entries for value, entries in indexes.items() if len(entries) > 1}
        for site in sites.values():
            site[field] = sorted(site[field])
    result = {'evaluation_sources_sha256': hashlib.sha256((ROOT / 'data/evaluation_sources.csv').read_bytes()).hexdigest(),
              'site_count': len(sites), 'sites': sites, 'shared_values': shared,
              'limitations': 'Saved visible HTML only. Patterns can miss identifiers or pick up unrelated text. No matching identifiers is not proof of unrelated ownership.'}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f"Compared {len(sites)} sites; shared identifiers: " + ', '.join(f'{key}={len(value)}' for key, value in shared.items()))

if __name__ == '__main__':
    main()

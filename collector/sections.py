"""Freeze the proposed labeling scope independently of the discovery manifest."""
import csv
import hashlib
import json
import re
from pathlib import Path
from bs4 import BeautifulSoup

BASE = Path('reports/expanded')
OUT = BASE / 'sections'
NAMES = {
    'iskra': 'Ремонт смартфонов',
    'ekc': 'Диагностика телефонов',
    'chinilkin': 'Ремонт смартфонов',
    'remont_telefonov_spb': 'Ремонт iPhone 11 Pro Max, 11 Pro, 11, XS Max, XS, XR, X',
}


def title(r):
    site = r['site_id']
    if site in NAMES:
        return NAMES[site]
    if site == 'usbshop44':
        return 'Ремонт телефонов' if r['rows'] == '12' else 'Замена стекла дисплея iPhone'
    name = re.split(r' в (?:Казани|Москве|Новосибирске|Омске|Екатеринбурге|Санкт[-‑]Петербурге)\b', r['section_name'])[0]
    name = name.replace('Сервис по ремонту', 'Ремонт').replace('Айфонов', 'iPhone')
    if ' — ремонт планшетов' in name:
        name = 'Неисправность планшета — ' + name.split(' — ')[0]
    return name


def save(name, rows):
    with (OUT / name).open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def main():
    OUT.mkdir(exist_ok=True)
    with (BASE / 'manifest.csv').open(encoding='utf-8-sig') as f:
        source = list(csv.DictReader(f))
    accepted, excluded, lines = [], [], []
    for r in source:
        raw = Path(r['archive_path']).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == r['sha256']
        if 'кнопочных телефонов' in r['section_name']:
            excluded.append(r | {'reason': 'Вне категории смартфонов и планшетов'})
            continue
        loc = json.loads(r['section_locator'])
        if r['stage'] == 'candidate':
            r['section_name'] = title(r)
            if r['site_id'] == 'iskra':
                loc['rows'] = 'tr:not(.t)'

            if r['site_id'] == 'redevice':
                loc['rows'] = '.price-table-item:not(:nth-child(2))'
        soup = BeautifulSoup(raw.decode(r['encoding']), 'html.parser')
        root = soup.select(loc['root'])[loc['index']]
        if r['stage'] == 'candidate' and r['site_id'] in ('asc', 'pedant', 'iskra'):
            for term in ('Гидрогелевая защита', 'Защита гидрогелевой', 'защитного стекла', 'Бронирование пленкой'):
                if term in root.get_text():
                    loc['rows'] += f':not(:-soup-contains("{term}"))'
        nodes = root.select(loc['rows'])[loc['start']:loc['end']]
        texts = [' '.join(x.get_text(' ', strip=True).split()) for x in nodes]
        assert texts and all(texts), r['page_id']
        digest = hashlib.sha256('\n'.join(texts).encode()).hexdigest()
        if loc == json.loads(r['section_locator']):
            assert digest == r['text_sha256'], r['page_id']
        else:
            assert len(texts) < int(r['rows'])
            assert not any(t.startswith(('Виды проводимых', 'Выезд курьера', 'Гидрогелевая защита')) for t in texts)
        r.update(section_locator=json.dumps(loc, ensure_ascii=False), rows=len(texts),
                 first=texts[0], last=texts[-1], text_sha256=digest)
        accepted.append(r)
        for i, t in enumerate(texts, 1):
            lines.append(dict(page_id=r['page_id'], section_name=r['section_name'],
                              row_order=i, preview=t))
    save('sections.csv', accepted)
    save('excluded.csv', excluded)
    save('rows.csv', lines)
    print(len(accepted), len(excluded), len(lines))


if __name__ == '__main__':
    main()

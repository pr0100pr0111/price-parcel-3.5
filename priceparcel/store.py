"""Immutable local snapshot. All paths in the database are logical, relative paths."""
import argparse
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import zipfile
from contextlib import closing
from .review_completion import row_key

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / 'local_data'
DB = LOCAL / 'priceparcel.sqlite3'
WORK = LOCAL / 'work'
CONFIG = 'config/dataset.json'
SAMPLE = 'data/review-final-v1/sample_manifest.json'
BASE = 'data/review-source-v1.csv'
TABLES = 'sources offers reviews measurements metrics errors events evidence'.split()


def digest(b):
    return hashlib.sha256(b).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def connect(path=DB):
    path = path.resolve()
    if not path.is_file():
        raise SystemExit('Нет локальной БД. Выполните python -m priceparcel.store restore local_data/original.zip')
    return sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)


def registry(db):
    result = json.loads((ROOT/'config/settings.json').read_bytes())
    for key, table in [('sites', 'sites'), ('pages', 'queue')]:
        result[key] = [json.loads(r[0]) for r in db.execute(
            f'SELECT metadata FROM {table} ORDER BY position')]
    return result


def import_registry(db, raw):
    d = json.loads(raw)
    for i, site in enumerate(d['sites']):
        db.execute('INSERT INTO sites VALUES(?,?,?)', (site['site_id'], i, json.dumps(site)))
    for i, page in enumerate(d['pages']):
        db.execute('INSERT INTO queue VALUES(?,?,?,?,?,?)',
                   (i, page['page_id'], page['site_id'], page['url'],
                    json.dumps(page['locator']), json.dumps(page)))


def destination(path, keys):
    if path.endswith('.jsonl'):
        return 'events'
    if path in ('data/review-final-v1/review_coord.csv','data/review-final-v1/review_u05.csv'):
        return 'reviews'
    if 'error_id' in keys:
        return 'errors'
    if 'precision' in keys:
        return 'metrics'
    if 'volume_pages' in keys:
        return 'measurements'
    if {'row_order','service_name','section_name','site_id','url'} <= set(keys):
        return 'offers'
    if 'section_locator' in keys:
        return 'sources'
    return 'evidence'


def parse(path, raw):
    if path.endswith('.csv'):
        reader = csv.DictReader(io.StringIO(raw.decode('utf-8-sig'), newline=''))
        return reader.fieldnames or [], reader
    return [], (json.loads(line) for line in raw.splitlines() if line.strip())


def insert_rows(db, aid, path, raw, sections, offer_ids):
    headers, rows = parse(path, raw)
    table = destination(path, headers)
    columns = [c[1] for c in db.execute(f'PRAGMA table_info({table})')]
    statement = f"INSERT INTO {table} VALUES({','.join('?' for _ in columns)})"
    n = 0
    for n, row in enumerate(rows, 1):
        values = dict(row, artifact=aid, n=n, fields=json.dumps(row, ensure_ascii=False))
        if table in ('sources','offers'):
            key = tuple(row.get(k,'') for k in ('site_id','url','section_name'))
            if key not in sections:
                sections[key] = db.execute('INSERT INTO sections(site_id,url,name) VALUES(?,?,?)', key).lastrowid
            values['section'] = sections[key]
            values['locator'] = row.get('section_locator')
            if table == 'offers':
                values['row_key'] = row_key(row)
        if table == 'offers':
            # Only identical complete rows share storage. Keep every occurrence.
            fields = values['fields']
            if fields not in offer_ids:
                offer_ids[fields] = db.execute(
                    '''INSERT INTO offer_values VALUES(
                       NULL,:section,:row_key,:row_order,:service_name,:price_type,
                       :amount,:amount_max,:condition,:parser_version,:fields)''',
                    {c: values.get(c) for c in columns}
                ).lastrowid
            db.execute('INSERT INTO offer_positions VALUES(?,?,?)', (aid,n,offer_ids[fields]))
        else:
            db.execute(statement, [values.get(c) for c in columns])
    db.execute('UPDATE artifact_paths SET records=?,headers=? WHERE id=?', (n,json.dumps(headers),aid))


def entries(bundle):
    manifest = json.loads(bundle.read('inventory.json'))
    for path in sorted(manifest, key=lambda p: (p != BASE, p != SAMPLE, p)):
        raw = bundle.read(path)
        require(digest(raw) == manifest[path]['sha256'] and len(raw)==manifest[path]['size'], path)
        yield path, raw, None
        if path.endswith('.zip'):
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                for member in archive.infolist():
                    yield path+'!/'+member.filename, archive.read(member), path


def populate(db, bundle):
    ids, sections, offer_ids = {}, {}, {}
    for path, raw, parent in entries(bundle):
        sha = digest(raw)
        db.execute('INSERT INTO file_contents VALUES(?,?) ON CONFLICT(sha256) DO NOTHING',
                   (sha,raw))
        aid = db.execute('INSERT INTO artifact_paths(path,version,parent,sha256) VALUES(?,?,?,?)',
                         (path,str(Path(path).parent),ids.get(parent),sha)).lastrowid
        ids[path] = aid
        if path == CONFIG:
            import_registry(db, raw)
        elif path == SAMPLE:
            sample = json.loads(raw)
            for key in sample['row_keys']:
                n, = db.execute('SELECT n FROM offers WHERE artifact=? AND row_key=?',
                                (ids[BASE],key)).fetchone()
                db.execute('INSERT INTO sample VALUES(?,?,?,?)',(key,aid,ids[BASE],n))
        elif path.endswith(('.csv','.jsonl')):
            insert_rows(db, aid, path, raw, sections, offer_ids)


def csv_bytes(db, aid, path, raw, headers):
    """Preserve column order, BOM, line endings and the exact decimal spelling."""
    headers = json.loads(headers)
    table = destination(path,headers)
    out = io.StringIO(newline='')
    writer = csv.DictWriter(out, headers, lineterminator='\r\n' if b'\r\n' in raw else '\n')
    writer.writeheader()
    for fields, in db.execute(f'SELECT fields FROM {table} WHERE artifact=? ORDER BY n',(aid,)):
        writer.writerow(json.loads(fields))
    return out.getvalue().encode('utf-8-sig' if raw.startswith(b'\xef\xbb\xbf') else 'utf-8')


def verify(db, bundle=None):
    require(db.execute('PRAGMA integrity_check').fetchall()==[('ok',)], 'SQLite integrity')
    require(not db.execute('PRAGMA foreign_key_check').fetchall(), 'FK')
    hashes = {}
    total = 0
    for aid,path,sha,raw,count in db.execute('SELECT id,path,sha256,content,records FROM artifacts'):
        require(digest(raw)==sha,path)
        hashes[path] = sha
        if count is None:
            continue
        headers, rows = parse(path,raw)
        table = destination(path,headers)
        saved = db.execute(f'SELECT fields FROM {table} WHERE artifact=? ORDER BY n',(aid,))
        n = 0
        for n,(row,(fields,)) in enumerate(zip(rows,saved,strict=True),1):
            require(json.loads(fields)==row, f'{path}:{n}')
        require(n==count,path)
        total += n
    if bundle:
        require(hashes=={p:digest(b) for p,b,_ in entries(bundle)},'Архив отличается от БД')
    require(db.execute('SELECT count(*) FROM reviews').fetchone()==(228,), 'reviews')
    require(db.execute('SELECT count(*) FROM sample').fetchone()==(114,), 'sample')
    require(db.execute("SELECT COUNT(*) FROM queue").fetchone()==(320,), 'queue')
    require(db.execute("SELECT COUNT(*) FROM reviews GROUP BY reviewer ORDER BY reviewer").fetchall()
            == [(114,), (114,)], 'reviewers')
    require(db.execute("""SELECT count(*) FROM sample s JOIN offers o
        ON o.artifact=s.gold AND o.n=s.n WHERE o.row_key<>s.row_key""").fetchone()==(0,), 'review keys')
    original = json.loads(db.execute('SELECT content FROM artifacts WHERE path=?',(CONFIG,)).fetchone()[0])
    require(registry(db)==original, CONFIG)
    for path,expected in [('data/gold_standard.csv',454), ('reports/category_447/gold_447.csv',447),
                          ('reports/category_447/excluded_navigator_offers.csv',7)]:
        require(db.execute('SELECT records FROM artifacts WHERE path=?',(path,)).fetchone()==(expected,),path)
    analyzed = db.execute('''SELECT count(DISTINCT error_id) FROM errors e
        JOIN artifacts a ON a.id=e.artifact WHERE a.path='reports/final-evaluation-v1/analyzed_errors.csv'
        AND trim(root_cause)<>'' AND trim(json_extract(fields,'$.import_impact'))<>'' ''').fetchone()[0]
    require(analyzed>=15, 'error analysis')
    print(len(hashes),'artifacts,',total,'rows')


def restore(archive, target=DB):
    target.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(archive) as bundle:
        if target.exists():
            with closing(connect(target)) as db:
                verify(db,bundle)
            return
        with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
            stage = Path(tmp)/'new.sqlite3'
            with closing(sqlite3.connect(stage)) as db:
                db.execute('PRAGMA foreign_keys=ON')
                db.executescript(Path(__file__).with_name('schema.sql').read_text())
                with db:
                    populate(db,bundle)
                    verify(db,bundle)
            os.link(stage,target)


def export(folder=WORK):
    folder = folder.resolve()
    with closing(connect()) as db:
        for aid,path,sha,raw,headers in db.execute(
                'SELECT id,path,sha256,content,headers FROM artifacts WHERE parent IS NULL'):
            dest = (folder/path).resolve()
            require(folder in dest.parents and path.startswith(('config/','data/','reports/','handover/')),path)
            require(digest(raw)==sha,path)
            if path.endswith('.csv'):
                raw = csv_bytes(db,aid,path,raw,headers)
                require(digest(raw)==sha,path)
            if path==CONFIG:
                data = json.loads(raw)
                data.update(registry(db))
                raw = (json.dumps(data,ensure_ascii=False,indent=2)+'\n').encode()
                require(digest(raw)==sha, 'Настройки отличаются от зафиксированной версии dataset.json')
            dest.parent.mkdir(parents=True,exist_ok=True)
            if dest.exists():
                require(dest.read_bytes()==raw, f'Изменён экспорт {dest}. Сохраните его и выберите чистый каталог.')
            else:
                with tempfile.NamedTemporaryFile(dir=dest.parent,delete=False) as f:
                    f.write(raw)
                os.replace(f.name,dest)
    return folder


def logical(path, folder=None):
    """Translate only paths inside the project that belong to the snapshot."""
    p = Path(path).resolve()
    if not p.is_relative_to(ROOT):
        return p
    rel = p.relative_to(ROOT)
    if rel.as_posix() != CONFIG and rel.parts[:1] not in [('data',),('reports',),('handover',)]:
        return p
    candidate = (folder or export()) / rel
    return candidate if candidate.exists() else p


def inputs(args):
    folder = None
    for name,value in vars(args).items():
        if name not in ('gold','sources','sections','dataset','review_folder','review_source',
                        'review_source_gold','review_base_gold','review_exclusions','benchmarks',
                        'restart','parser_sources','prediction','predictions_a','predictions_b',
                        'csv','baseline','resumed','source_gold','folder','analyses'):
            continue
        if name == 'prediction' and value:
            args.prediction = [method+'='+str(logical(path)) for method,path in
                               (item.split('=',1) for item in value)]
        elif isinstance(value,(Path,str)):
            path = Path(value).resolve()
            if path.is_relative_to(ROOT) and path.relative_to(ROOT).parts[:1] in [
                    ('config',),('data',),('reports',),('handover',)]:
                folder = folder or export()
                mapped = logical(path,folder)
                setattr(args,name,str(mapped) if isinstance(value,str) else mapped)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action',choices=['restore','verify','export','backup','attach'])
    parser.add_argument('path',nargs='?',type=Path)
    a = parser.parse_args()
    if a.action in ('restore','backup','attach') and not a.path:
        parser.error('Нужен путь к локальному файлу')
    if a.action=='restore':
        restore(a.path)
    elif a.action=='export':
        print(export(a.path or WORK))
    elif a.action=='verify':
        with closing(connect()) as db:
            verify(db)
    else:
        source,target = (DB,a.path) if a.action=='backup' else (a.path,DB)
        target.parent.mkdir(parents=True,exist_ok=True)
        with closing(connect(source)) as db, tempfile.TemporaryDirectory(dir=target.parent) as tmp:
            stage = Path(tmp)/'copy'
            with closing(sqlite3.connect(stage)) as copy:
                db.backup(copy)
                verify(copy)
            os.link(stage,target)
    result = a.path if a.action=='backup' else DB
    with result.open('rb') as stream:
        h = hashlib.sha256()
        for block in iter(lambda: stream.read(1024*1024), b''):
            h.update(block)
    print(h.hexdigest(), result)


if __name__=='__main__':
    main()

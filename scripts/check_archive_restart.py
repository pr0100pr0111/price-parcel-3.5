"""Offline audit; unmodified external branch snapshots, real SIGKILL and replayed HTML.
Run from repository root with --snapshots ../branch-audit --out reports/archive_restart.
Requires beautifulsoup4 and requests. Does not download pages or alter snapshots.
"""
import argparse
import csv
import hashlib
import importlib.util
import inspect
import json
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import sys
from collections import Counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from priceparcel.evaluation import read_csv, write_csv, REQUIRED
from priceparcel.restart import compare_runs
from priceparcel.contract import PREDICTION


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
    tmp.replace(path)


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def boundary():
    print('INTERRUPTION_BOUNDARY', flush=True)
    os.kill(os.getpid(), signal.SIGSTOP)


def worker(args):
    from bs4 import BeautifulSoup
    snapshots, out = args.snapshots, args.out
    archive = snapshots / 'u02_archive'
    sources = read_sources(archive)
    available = [r for r in sources if r['status'] == 'downloaded']
    out.mkdir(parents=True, exist_ok=True)
    if args.worker == 'collector':
        import requests
        c = load_module('collector_audit', archive / 'collector/collector.py')
        c.PROJECT_ROOT = out
        c.DATA_DIR = out / 'data'
        c.STATE_DB = c.DATA_DIR / 'archive_state.sqlite3'
        c.SOURCES_CSV = c.DATA_DIR / 'sources.csv'
        c.HTML_DIR = c.DATA_DIR / 'html'
        c.CONFIG_FILE = out / 'config/dataset.json'
        config = json.loads((archive / 'config/dataset.json').read_text())
        config['sites'] = [s for s in config['sites'] if s['site_id'] in {r['site_id'] for r in available}]
        save(c.CONFIG_FILE, config)
        by_url = {r['url']: r for r in available}
        class ReplaySession:
            def get(self, url, **kwargs):
                row = by_url[url]
                response = requests.Response()
                response.status_code = 200
                response._content = (archive / row['archive_path']).read_bytes()
                response.url = row['final_url']
                response.headers['Content-Type'] = row['content_type']
                return response
            def close(self):
                pass
        c.make_session = ReplaySession
        original = c.write_sources_csv
        def write_and_stop(rows):
            original(rows)
            if args.stop and sum(r['status'] == 'downloaded' for r in rows) == 5:
                boundary()
        c.write_sources_csv = write_and_stop
        sys.argv = ['collector', '--delay', '0']
        raise SystemExit(c.main())
    # Parser checkpointing below belongs to this audit harness, not to the methods.
    jobs = parser_jobs(args.scope, archive, sources)
    if args.worker == 'a':
        sys.path.insert(0, str(snapshots / 'parcel_a/Parcel_A'))
        parser = load_module('parser_a_audit', snapshots / 'parcel_a/Parcel_A/parcel.py')
    else:
        parser = load_module('parser_b_audit', snapshots / 'parse_b/parser_B/parse_tables.py')
    code_file = snapshots / ('parcel_a/Parcel_A/parcel.py' if args.worker == 'a' else 'parse_b/parser_B/parse_tables.py')
    version_files = [code_file]
    normalizer = snapshots / ('parcel_a/Parcel_A/normalization.py' if args.worker == 'a' else 'parse_b/Parcel_A/normalization.py')
    if normalizer.exists():
        version_files.append(normalizer)
    checkpoints, events = [], []
    stop_after = max(1, len(jobs)//2) if args.scope == 'train' else 1
    for i, section in enumerate(jobs):
        html_file = Path(section['html_path'])
        html = html_file.read_bytes()
        assert digest(html_file) == section['source_sha256'], 'Input HTML changed'
        target = out / f'checkpoint_{i}.json'
        job = {'source_sha256': digest(html_file), 'code_sha256': [digest(p) for p in version_files], 'section': section}
        event = {'section': i, 'site_id': section['site_id'], 'url': section['url'], 'section_name': section['section_name']}
        if target.exists():
            checkpoint = json.loads(target.read_text())
            assert checkpoint['job'] == job, 'Stale checkpoint'
            event['action'] = 'skip_committed'
        else:
            if args.worker == 'a':
                options = {'locator': section['section_locator'], 'explicit_note': section.get('footnote', '')} if 'locator' in inspect.signature(parser.parse_html).parameters else {'section_selector': section['section_locator']}
                rows = parser.parse_html(html, section['site_id'], 'train', section['url'], section['section_name'], **options)
            elif 'locator' in inspect.signature(parser.parse_prices).parameters:
                values = parser.parse_prices(html, section['url'], site_id=section['site_id'], split='train', section_name=section['section_name'], locator=section['section_locator'], footnote=section.get('footnote',''))
                rows = [dict(zip(parser.FIELDS, value)) for value in values]
            else:
                soup = BeautifulSoup(html, 'html.parser')
                tables = soup.select(section['section_locator'])
                assert len(tables) == 1
                rows = []
                if hasattr(parser, 'FIELDS'):
                    values = parser.parse_prices(str(tables[0]), section['url'], site_id=section['site_id'], split='train', section_name=section['section_name'])
                    rows = [dict(zip(parser.FIELDS, value)) for value in values]
                else:
                    for values in parser.parse_prices(str(tables[0]), section['url']):
                        row = dict(zip(['url', 'row_order', 'service_name', 'price_type', 'amount', 'currency', 'condition'], values))
                        row.update(site_id=section['site_id'], split='train', section_name=section['section_name'], amount_max='', unit='', raw_text='')
                        rows.append(row)
            save(target, {'job': job, 'rows': rows})
            event.update(action='parsed', rows=len(rows))
        events.append(event)
        checkpoints.append(target)
        if args.stop and i+1 == stop_after:
            boundary()
    rows = [r for p in checkpoints for r in json.loads(p.read_text())['rows']]
    write_csv(out / 'predictions.csv', rows, (PREDICTION if rows and all('parser_version' in r for r in rows) else list(dict.fromkeys(REQUIRED + ['amount_max', 'raw_text']))))
    save(out / 'events.json', events)


def parser_jobs(scope, archive, sources):
    if scope == 'train':
        jobs = []
        for row in sources:
            if row['split'] != 'train' or row.get('section_status') != 'frozen_v1':
                continue
            if row['status'] != 'downloaded' or not row.get('sha256'):
                raise ValueError('Frozen train input missing')
            jobs.append(dict(site_id=row['site_id'], url=row['url'], section_name=row['section_name'],
                section_locator=json.loads(row['section_locator']), source_sha256=row['sha256'],
                html_path=str(archive/row['archive_path']), footnote=''))
    else:
        manifest = json.loads((ROOT / 'data/pilot/sections_u01.json').read_text())
        path = archive / next(row['archive_path'] for row in sources if row['site_id'] == manifest['site_id'] and row['url'] == manifest['url'] and row['status']=='downloaded')
        jobs = [dict(section, site_id=manifest['site_id'], url=manifest['url'],
                     source_sha256=manifest['source_sha256'], html_path=str(path)) for section in manifest['sections']]
    if not jobs:
        raise ValueError('No frozen sections selected')
    keys = [(job['site_id'],job['url'],job['section_name']) for job in jobs]
    if len(set(keys)) != len(keys):
        raise ValueError('Duplicate section jobs')
    return jobs


def read_sources(archive):
    with (archive / 'data/sources.csv').open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def launch(args, kind, folder, stop=False):
    command = [sys.executable, str(Path(__file__).resolve()), '--snapshots', str(args.snapshots), '--out', str(folder), '--worker', kind, '--scope', args.scope]
    if stop:
        command.append('--stop')
    with (folder.parent / (folder.name + ('_interrupted.log' if stop else '_run.log'))).open('w') as log:
        p = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=log, text=True)
        interrupted = False
        for line in p.stdout:
            log.write(line); log.flush()
            if 'INTERRUPTION_BOUNDARY' in line:
                p.kill()
                interrupted = True
                break
        code = p.wait(timeout=45)
    assert (code == -signal.SIGKILL and interrupted) if stop else code == 0, (kind, code)
    return code


def main(args):
    from bs4 import BeautifulSoup
    out = args.out
    if out.exists():
        raise SystemExit('Output must be new; choose another --out to retain evidence.')
    out.mkdir(parents=True)
    archive = args.snapshots / 'u02_archive'
    sources = read_sources(archive)
    db = sqlite3.connect('file:' + str(archive / 'data/archive_state.sqlite3') + '?mode=ro', uri=True)
    db.row_factory = sqlite3.Row
    state_columns = {r[1] for r in db.execute('pragma table_info(archive_state)')}
    state_key = 'page_id' if 'page_id' in state_columns else 'site_id'
    states = {r[state_key]: dict(r) for r in db.execute('select * from archive_state')}
    db.close()
    page_audit = []
    for row in sources:
        path = archive / row['archive_path'] if row['archive_path'] else None
        item = {k: row[k] for k in ['site_id', 'split', 'url', 'status', 'archive_path', 'error']}
        item['issues'] = []
        if row['status'] == 'downloaded':
            assert path and path.is_file()
            payload = path.read_bytes()
            soup = BeautifulSoup(payload, 'html.parser')
            item.update(bytes=len(payload), sha256=digest(path), title=soup.title.get_text(' ', strip=True) if soup.title else '', tables=len(soup.select('table')), rows_tr=len(soup.select('tr')))
            if len(payload) != int(row['bytes']): item['issues'].append('csv_size_mismatch')
            state = states.get(row.get(state_key, row['site_id']), {})
            if any(str(state.get(k)) != row[v] for k,v in [('bytes','bytes'),('status','status'),('url','url'),('archive_path','archive_path')]): item['issues'].append('database_mismatch')
            if not soup.find('html'): item['issues'].append('no_html_element')
        else:
            item['issues'].append('not_downloaded')
        item['section_locator_present'] = bool(row['section_locator'])
        item['ownership_verified'] = row['ownership_verified']
        page_audit.append(item)
    hashes = Counter(r['sha256'] for r in page_audit if 'sha256' in r)
    audit = {'configured_pages': len(sources), 'downloaded_pages': sum(hashes.values()), 'downloaded_records': sum(hashes.values()), 'distinct_downloaded_urls': len({r['url'] for r in page_audit if 'sha256' in r}), 'downloaded_splits': dict(Counter(r['split'] for r in page_audit if 'sha256' in r)), 'duplicate_payloads': [h for h,n in hashes.items() if n>1], 'missing_pages': [r['site_id'] for r in page_audit if 'sha256' not in r], 'locators_configured': sum(r['section_locator_present'] for r in page_audit), 'owners_confirmed': sum(r['ownership_verified'].lower()=='true' for r in page_audit), 'legacy_files_excluded': len(list((archive/'data/html').glob('page_*.html'))), 'pages': page_audit, 'scope': 'HTML integrity and metadata, not manual price annotation; no holdout parser tuning.'}
    save(out / 'archive_audit.json', audit)
    results = {}
    for kind in ['collector', 'a', 'b']:
        base, resumed = out / (kind+'_continuous'), out / (kind+'_resumed')
        launch(args, kind, base)
        killed = launch(args, kind, resumed, True)
        launch(args, kind, resumed)
        if kind == 'collector':
            a = {str(p.relative_to(base)): digest(p) for p in base.glob('data/html/*/*/*.html')}
            b = {str(p.relative_to(resumed)): digest(p) for p in resumed.glob('data/html/*/*/*.html')}
            rows_a, rows_b = read_sources(base), read_sources(resumed)
            compared = ['site_id','split','url','status','http_status','title','tables','rows_tr','json_ld','bytes','archive_path','final_url','content_type','error']
            ma = [{k:r[k] for k in compared} for r in rows_a]
            mb = [{k:r[k] for k in compared} for r in rows_b]
            conn = sqlite3.connect(resumed/'data/archive_state.sqlite3')
            columns = {r[1] for r in conn.execute('pragma table_info(archive_state)')}
            key = 'page_id' if 'page_id' in columns else 'site_id'
            attempts = dict(conn.execute(f'select {key},attempts from archive_state')); conn.close()
            results[kind] = {'kill_exit_code': killed, 'pages':len(a), 'same_html':a==b, 'same_stable_metadata':ma==mb, 'all_attempts_one':all(n==1 for n in attempts.values()), 'skips_after_restart':5, 'passed':a==b and ma==mb and all(n==1 for n in attempts.values()), 'scope':'Native collector persistence with archived HTTP payload replay; timestamps excluded; no live-network resilience claim.'}
        else:
            results[kind] = compare_runs(read_csv(base/'predictions.csv'), read_csv(resumed/'predictions.csv'))
            results[kind]['comparison_passed'] = results[kind]['passed']
            results[kind]['nonempty_output'] = bool(results[kind]['baseline_rows'])
            results[kind]['passed'] = results[kind]['passed'] and results[kind]['nonempty_output']
            events = json.loads((resumed/'events.json').read_text())
            results[kind].update(kill_exit_code=killed, sections=len(events), sites=len({e['site_id'] for e in events}), skipped_sections=sum(e['action']=='skip_committed' for e in events), split='train', checkpoint_owner='coordinator audit harness; parsers have no native resume', events=events)
    save(out / 'restart_results.json', results)
    save(out / 'input_hashes.json', {str(p.relative_to(args.snapshots)): digest(p) for p in [archive/'collector/collector.py', args.snapshots/'parcel_a/Parcel_A/parcel.py', args.snapshots/'parcel_a/Parcel_A/normalization.py', args.snapshots/'parse_b/parser_B/parse_tables.py', archive/'config/dataset.json', archive/'data/sources.csv']})
    print(json.dumps({'archive':{k:v for k,v in audit.items() if k!='pages'}, 'restart':results}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--snapshots', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--worker', choices=['collector','a','b'])
    p.add_argument('--stop', action='store_true')
    p.add_argument('--scope', choices=['pilot','train'], default='pilot')
    args = p.parse_args()
    args.snapshots = args.snapshots.resolve(); args.out = args.out.resolve()
    if args.worker: worker(args)
    else: main(args)

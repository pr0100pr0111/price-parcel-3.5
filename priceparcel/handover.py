"""Read-only preflight of independently delivered branch artifacts."""
import csv
import hashlib
import json
import sqlite3
from collections import Counter
from pathlib import Path
from urllib.parse import urldefrag
from .contract import check_contract
from .quality import gold_readiness


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_table(path):
    with Path(path).open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def scope(row):
    return row['site_id'], urldefrag(row['url'])[0], row['section_name']


def check_section_boundaries(sources_path, sections_path):
    def load(path):
        with Path(path).open(encoding="utf-8-sig", newline="") as stream:
            return list(csv.DictReader(stream))
    def indexed(rows):
        result = {}
        for row in rows:
            key = (row["site_id"], row["url"].split("#")[0], row["section_name"])
            if key in result:
                raise ValueError(f"Повтор раздела: {key}")
            locator = row["section_locator"]
            if locator.lstrip().startswith("{"):
                locator = json.loads(locator)
            result[key] = (row["split"], locator, row["sha256"])
        return result
    if indexed(load(sources_path)) != indexed(load(sections_path)):
        raise ValueError("Границы разделов источника и эталонного манифеста отличаются")


def inspect_handover(gold_path, sources_path, dataset_path, predictions, state_db_path=None, sections_path=None):
    issues, warnings, inputs = [], [], {}
    def record(label, path):
        path = Path(path).resolve()
        inputs[label] = {'path': str(path), 'sha256': sha(path)}
        return path
    gold_path = record('gold', gold_path)
    sources_path = record('sources', sources_path)
    dataset_path = record('dataset', dataset_path)
    dataset = json.loads(dataset_path.read_text(encoding='utf-8'))
    sources = read_table(sources_path)
    downloaded = [r for r in sources if r['status'] == 'downloaded']
    source_index = {(r['site_id'], urldefrag(r['url'])[0]): r for r in downloaded}
    if len(source_index) != len(downloaded):
        issues.append('archive_duplicate_site_url')
    distinct_urls = {urldefrag(r['url'])[0] for r in downloaded}
    if len(distinct_urls) != len(source_index):
        issues.append('archive_url_multiple_site_ids')
    archive_root = sources_path.parent.parent
    archive_issues, payload_hashes = [], Counter()
    database_schema = []
    state_db = Path(state_db_path).resolve() if state_db_path else archive_root / 'data/archive_state.sqlite3'
    if state_db_path and not state_db.exists():
        issues.append('runtime_state_database_missing')
    if state_db.exists():
        connection = sqlite3.connect(state_db.as_uri() + '?mode=ro', uri=True)
        try:
            database_schema = [r[1] for r in connection.execute('pragma table_info(archive_state)')]
        finally:
            connection.close()
        if any(r.get('page_id') for r in sources) and 'page_id' not in database_schema:
            if state_db_path:
                issues.append('archive_state_schema_missing_page_id')
            else:
                warnings.append('legacy_snapshot_db_missing_page_id_runtime_not_checked')
    for row in downloaded:
        path = (archive_root / row['archive_path']).resolve()
        if archive_root not in path.parents:
            archive_issues.append({'page': row['url'], 'error': 'path_outside_archive'})
            continue
        if not path.is_file():
            archive_issues.append({'page': row['url'], 'error': 'missing_html'})
            continue
        actual = sha(path)
        payload_hashes[actual] += 1
        if path.stat().st_size != int(row['bytes']) or (row.get('sha256') and row['sha256'] != actual):
            archive_issues.append({'page': row['url'], 'error': 'size_or_hash_mismatch'})
    if archive_issues:
        issues.append('archive_integrity')
    if len(distinct_urls) < 20:
        issues.append('archive_below_20_pages')
    if any(n > 1 for n in payload_hashes.values()):
        warnings.append('archive_contains_identical_payloads')
    try:
        gold = check_contract(gold_path, 'gold')
        gold_contract = 'passed'
    except ValueError as error:
        gold = read_table(gold_path)
        gold_contract = str(error)
        issues.append('gold_contract')
    readiness = gold_readiness(gold, dataset)
    gold_scope = {scope(r) for r in gold}
    missing_sources = sorted({(r['site_id'], urldefrag(r['url'])[0]) for r in gold} - set(source_index))
    if missing_sources:
        issues.append('gold_urls_absent_from_archive')
    split_mismatches = sorted({(r['site_id'], r['url']) for r in gold
        if (r['site_id'], urldefrag(r['url'])[0]) in source_index
        and source_index[(r['site_id'], urldefrag(r['url'])[0])]['split'] != r['split']})
    if split_mismatches:
        issues.append('gold_archive_split_mismatch')
    declared_sections = downloaded
    if sections_path:
        sections_path = record('sections', sections_path)
        declared_sections = read_table(sections_path)
        declared_keys = [scope(r) for r in declared_sections]
        if len(set(declared_keys)) != len(declared_keys):
            issues.append('duplicate_section_declarations')
        for row in declared_sections:
            page = source_index.get((row['site_id'], urldefrag(row['url'])[0]))
            if not page or row['split'] != page['split'] or not row.get('section_locator') or not row.get('sha256'):
                issues.append('invalid_section_declaration')
            elif row['sha256'] != sha(archive_root / page['archive_path']):
                issues.append('section_manifest_hash_mismatch')
    declared_scope = {scope(row) for row in declared_sections}
    sections_unaligned = []
    for sid, url, section in sorted(gold_scope):
        source = source_index.get((sid, url))
        if source and (sid, url, section) not in declared_scope:
            sections_unaligned.append({'site_id': sid, 'url': url, 'gold_section': section,
                                       'source_section': source.get('section_name')})
    if sections_unaligned:
        issues.append('section_manifest_not_aligned')
    unconfirmed = sum(r.get('annotation_status') != 'confirmed' or r.get('labeled_by') not in {'u01','u02','u03','u04','u05'} for r in gold)
    results = {}
    if len(predictions) != 2:
        issues.append('two_methods_required')
    for method, path in predictions.items():
        path = record('prediction:' + method, path)
        try:
            rows = check_contract(path, 'prediction')
            contract = 'passed'
        except ValueError as error:
            rows = read_table(path)
            contract = str(error)
            issues.append('prediction_contract:' + method)
        outside = sorted({scope(r) for r in rows} - gold_scope)
        if outside:
            warnings.append('out_of_gold_scope:' + method)
        if not rows:
            warnings.append('empty_predictions:' + method)
        results[method] = {'rows': len(rows), 'contract': contract,
            'versions': sorted({r.get('parser_version', '') for r in rows}),
            'missing_sections': sorted(gold_scope - {scope(r) for r in rows}),
            'outside_sections': outside, 'note': 'Missing sections can be a real zero result; this is not an accuracy estimate.'}
    if unconfirmed:
        warnings.append('human_confirmation_pending')
    if not readiness['ready']:
        warnings.append('gold_minimum_or_owners_pending')
    blockers = list(issues)
    if unconfirmed:
        blockers.append('unconfirmed_gold_rows')
    if not readiness['ready']:
        blockers.append('gold_not_ready')
    blockers.append('independent_review_and_experiment_provenance_require_coordinator_signoff')
    return {'inputs': inputs, 'archive': {'downloaded_pages': len(distinct_urls), 'downloaded_records': len(downloaded),
        'site_ids': len({r['site_id'] for r in downloaded}), 'database_columns': database_schema, 'database_path': str(state_db), 'runtime_state_explicit': bool(state_db_path), 'integrity_issues': archive_issues,
        'failed_sources': [r['url'] for r in sources if r['status'] != 'downloaded']},
        'gold': {'rows': len(gold), 'pages': len({urldefrag(r['url'])[0] for r in gold}),
                 'contract': gold_contract, 'unconfirmed_rows': unconfirmed, 'readiness': readiness,
                 'missing_archive_pages': missing_sources, 'split_mismatches': split_mismatches,
                 'section_mismatches': sections_unaligned},
        'predictions': results, 'technical_issues': issues, 'warnings': warnings,
        'technical_ready': not issues, 'final_blockers': blockers,
        'note': 'No metrics computed, no data changed. Technical readiness is not approval of final research results.'}

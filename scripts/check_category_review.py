"""Verify category subset against the original, independently reviewed 454-row snapshot."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0,str(ROOT))
from priceparcel.store import export
ROOT = export()
from priceparcel.review_completion import check_review_completion, row_key


def read(path):
    with path.open(encoding='utf-8', newline='') as stream:
        return list(csv.DictReader(stream))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    if args.out.exists():
        parser.error('Choose a new report path')
    original = ROOT / 'data/review-source-v1.csv'
    gold = ROOT / 'data/gold_standard.csv'
    subset = ROOT / 'reports/category_447/gold_447.csv'
    excluded = ROOT / 'reports/category_447/excluded_navigator_offers.csv'
    folder = ROOT / 'data/review-final-v1'
    review = check_review_completion(folder, original, gold)
    original_rows = read(gold)
    expected_excluded = [row for row in original_rows if row['site_id'] == 'helpservis' and int(row['row_order']) >= 27]
    expected_subset = [row for row in original_rows if not (row['site_id'] == 'helpservis' and int(row['row_order']) >= 27)]
    if read(excluded) != expected_excluded or read(subset) != expected_subset:
        raise ValueError('Filtered gold or exclusions do not match original source')
    manifest = json.loads((folder / 'sample_manifest.json').read_text(encoding='utf-8'))
    retained = set(row_key(row) for row in expected_subset)
    selected = [key for key in manifest['row_keys'] if key in retained]
    if len(selected) / len(expected_subset) < .25:
        raise ValueError('Retained review covers less than 25 percent')
    result = {'passed': True, 'source_gold_sha256': digest(gold), 'category_gold_sha256': digest(subset),
              'source_sample_size': len(manifest['row_keys']), 'excluded_gold_count': len(expected_excluded),
              'retained_sample_size': len(selected), 'category_gold_count': len(expected_subset),
              'coverage': len(selected) / len(expected_subset), 'retained_row_keys': selected,
              'original_reviewers': review['reviewers'], 'source_review_evidence': review['evidence_sha256'],
              'limitation': 'Original 114/454 random sample restricted to category: 113/447. No new sample or reviews were generated. Human independence relies on coordinator statement.'}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f"Validated {len(selected)}/{len(expected_subset)} retained reviewed rows")

if __name__ == '__main__':
    main()

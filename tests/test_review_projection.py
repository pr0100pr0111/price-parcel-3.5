"""Check that filtering cannot invent review coverage or alter reviewed rows."""
import csv
import tempfile
import unittest
from pathlib import Path

from priceparcel.contract import GOLD
from priceparcel.evaluation import write_csv
from priceparcel.review_completion import check_review_projection

from priceparcel.store import export
ROOT = export()


class ReviewProjectionTests(unittest.TestCase):
    def setUp(self):
        self.folder = ROOT / 'data/review-final-v1'
        self.source = ROOT / 'data/review-source-v1.csv'
        self.base = ROOT / 'data/gold_standard.csv'
        self.subset = ROOT / 'reports/category_447/gold_447.csv'
        self.excluded = ROOT / 'reports/category_447/excluded_navigator_offers.csv'

    def test_existing_projection_has_independent_coverage(self):
        result = check_review_projection(self.folder, self.source, self.base, self.subset, self.excluded)
        self.assertEqual((result['base_rows'], result['final_rows'], result['reviewed_rows']), (454, 447, 113))
        self.assertEqual(result['excluded_rows'], 7)

    def test_modified_and_unlisted_rows_are_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'gold.csv'
            with self.subset.open(encoding='utf-8', newline='') as stream:
                rows = list(csv.DictReader(stream))
            rows[0]['amount'] = '999999'
            write_csv(path, rows, GOLD)
            with self.assertRaises(ValueError):
                check_review_projection(self.folder, self.source, self.base, path, self.excluded)
            write_csv(path, rows[1:], GOLD)
            with self.assertRaises(ValueError):
                check_review_projection(self.folder, self.source, self.base, path, self.excluded)

    def test_sample_coverage_cannot_drop_below_quarter(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            with self.base.open(encoding='utf-8', newline='') as stream:
                rows = list(csv.DictReader(stream))
            from priceparcel.review_completion import row_key
            import json
            sample = set(json.loads((self.folder / 'sample_manifest.json').read_text())['row_keys'])
            keep = [r for r in rows if row_key(r) not in sample]
            removed = [r for r in rows if row_key(r) in sample]
            subset, excluded = folder / 'subset.csv', folder / 'excluded.csv'
            write_csv(subset, keep, GOLD)
            write_csv(excluded, removed, GOLD)
            with self.assertRaisesRegex(ValueError, '25%'):
                check_review_projection(self.folder, self.source, self.base, subset, excluded)


if __name__ == '__main__':
    unittest.main()

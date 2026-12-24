"""Integration checks against the delivered snapshot, without generating evidence."""
from contextlib import closing
import hashlib
from pathlib import Path
import tempfile
import unittest

from priceparcel.store import connect, export, registry


class SnapshotTests(unittest.TestCase):
    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp, closing(connect()) as db:
            out = export(Path(tmp))
            paths = dict(db.execute('SELECT path,sha256 FROM artifacts WHERE parent IS NULL'))
            screening = {'data/pilot/screening/docs/sources.md',
                         'data/pilot/screening/docs/templates/sources_template.csv'}
            self.assertEqual(len(paths.keys() - screening), 160)
            if screening.intersection(paths):
                self.assertTrue(screening.issubset(paths))
                self.assertEqual(db.execute(
                    "SELECT records FROM artifacts WHERE path=?",
                    ('data/pilot/screening/docs/templates/sources_template.csv',)
                ).fetchone(), (14,))
            for path, sha in paths.items():
                self.assertEqual(hashlib.sha256((out/path).read_bytes()).hexdigest(), sha, path)
            file = out/'data/gold_standard.csv'
            file.write_bytes(file.read_bytes()+b'\n')
            with self.assertRaises(ValueError):
                export(out)

    def test_sources_and_reviews(self):
        with closing(connect()) as db:
            self.assertEqual(len(registry(db)['pages']),320)
            self.assertEqual(db.execute("""
                SELECT count(DISTINCT n),count(DISTINCT sha256) FROM html_sources
                WHERE artifact=(SELECT id FROM artifacts WHERE path='reports/category_447/evaluation_sources_447.csv')
            """).fetchone(), (28,21))
            self.assertEqual(db.execute("""
                SELECT count(*) FROM (SELECT row_key FROM reviews GROUP BY row_key
                HAVING count(DISTINCT reviewer)=2 AND min(checked)='true')
            """).fetchone(), (114,))
            self.assertEqual(db.execute("""
                SELECT count(DISTINCT s.row_key) FROM sample s JOIN offers o USING(row_key)
                JOIN artifacts a ON o.artifact=a.id WHERE a.path='reports/category_447/gold_447.csv'
            """).fetchone(), (113,))

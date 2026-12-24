"""Integration checks against the delivered snapshot, without generating evidence."""
from contextlib import closing
import csv
import hashlib
import io
import json
import sqlite3
import zipfile
from pathlib import Path
import tempfile
import unittest

from priceparcel.store import ROOT, connect, export, populate, registry


class CompactStorageTests(unittest.TestCase):
    def test_equal_files_and_repeated_rows_preserve_each_occurrence(self):
        raw = (b'site_id,url,section_name,row_order,service_name,amount\n'
               b's,https://s.test/,prices,1,repair,0\n'
               b's,https://s.test/,prices,1,repair,0\n'
               b's,https://s.test/,prices,1,repair,\n')
        info = dict(size=len(raw), sha256=hashlib.sha256(raw).hexdigest())
        with closing(sqlite3.connect(':memory:')) as db, zipfile.ZipFile(io.BytesIO(), 'w') as archive:
            db.execute('PRAGMA foreign_keys=ON')
            db.executescript((ROOT/'priceparcel/schema.sql').read_text())
            paths = ['first.csv', 'repeat.csv']
            archive.writestr('inventory.json', json.dumps(dict.fromkeys(paths, info)))
            for path in paths:
                archive.writestr(path, raw)
            populate(db, archive)
            self.assertEqual(db.execute('SELECT count(*) FROM file_contents').fetchone(), (1,))
            self.assertEqual(db.execute('SELECT count(*) FROM offer_values').fetchone(), (2,))
            rows = db.execute('SELECT path,n,amount FROM offers JOIN artifacts ON artifact=id '
                              'ORDER BY path,n').fetchall()
            self.assertEqual(rows, [(p,n,v) for p in paths for n,v in enumerate(['0','0',''],1)])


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

                def read_rows(path):
                    with (out / path).open(encoding="utf-8-sig", newline="") as stream:
                        return list(csv.DictReader(stream))

                rows = read_rows("data/pilot/screening/docs/templates/sources_template.csv")
                self.assertIn(len(rows), (14, 22))  # Earlier snapshots have only the pilot.
                journal = {row["url"] for row in rows}
                self.assertEqual(len(journal), len(rows))
                if len(rows) == 22:
                    final = {r["url"]: r["split"] for r in read_rows("data/sources.csv")}
                    self.assertEqual(journal, set(final) | {"https://quantumservice.ru/pricelist"})
                    if "split" in rows[0]:
                        for row in rows:
                            self.assertEqual(row["split"], final.get(row["url"], ""), row["url"])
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

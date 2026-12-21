import csv
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from run_train import run


class TrainRunnerTests(unittest.TestCase):
    def test_train_only_hash_and_frozen_sections(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = root / "data"
            data.mkdir()
            html = b'<table><tr><td>Service</td><td>100 RUB</td></tr></table>'
            (data / "price.html").write_bytes(html)
            keys = ["site_id", "url", "split", "section_status", "status", "section_name",
                    "section_locator", "archive_path", "sha256"]
            rows = [
                dict(site_id="train", url="https://example.org", split="train", section_status="frozen_v1",
                     status="downloaded", section_name="Price", section_locator=json.dumps({"root": "table"}),
                     archive_path="data/price.html", sha256=hashlib.sha256(html).hexdigest()),
                # Neither holdout nor draft may be opened: paths intentionally don't exist.
                dict(site_id="holdout", url="https://example.net", split="holdout", section_status="frozen_v1",
                     status="downloaded", section_name="Hidden", archive_path="missing.html"),
                dict(site_id="draft", url="https://example.com", split="train", section_status="draft",
                     status="downloaded", section_name="Draft", archive_path="missing.html"),
            ]
            sources = data / "sources.csv"
            with sources.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, keys)
                writer.writeheader()
                writer.writerows(rows)
            offers, log = run(sources)
            self.assertEqual(len(log), 1)
            self.assertEqual([(r["site_id"], r["split"], r["amount"]) for r in offers],
                             [("train", "train", "100")])
            (data / "price.html").write_bytes(html + b" ")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                run(sources)


if __name__ == "__main__":
    unittest.main()

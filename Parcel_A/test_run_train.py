import csv
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from run_train import run, process_section


class TrainRunnerTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.data = self.root / "data"
        self.data.mkdir()
        self.html = b'<table><tr><td>Service</td><td>100 RUB</td></tr></table>'
        self.sources = self.data / "sources.csv"
        self.output = self.root / "result.csv"
        self.rows = []
        for index in range(3):
            name = f"site{index}"
            self.rows.append(dict(
                site_id=name, url=f"https://example.org/{name}", split="train",
                section_status="frozen_v1", status="downloaded", section_name="Price",
                section_locator=json.dumps({"root": "table"}),
                archive_path=f"data/{name}.html", sha256=hashlib.sha256(self.html).hexdigest(),
            ))
            (self.data / f"{name}.html").write_bytes(self.html)
        for split, status in (("holdout", "frozen_v1"), ("train", "draft")):
            row = self.rows[0].copy()
            row.update(site_id="excluded", split=split, section_status=status, archive_path="missing.html")
            self.rows.append(row)
        self.write_manifest()

    def write_manifest(self):
        with self.sources.open("w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=list(self.rows[0]))
            writer.writeheader()
            writer.writerows(self.rows)

    def test_train_only_and_hash_error(self):
        offers, log = run(self.sources)
        self.assertEqual(len(log), 3)
        self.assertEqual([r["site_id"] for r in offers], ["site0", "site1", "site2"])
        (self.data / "site1.html").write_bytes(self.html + b" ")
        offers, log = run(self.sources)
        self.assertEqual([r["site_id"] for r in offers], ["site0", "site2"])
        self.assertEqual(log[1]["status"], "error")
        self.assertIn("SHA-256", log[1]["error"])

    def test_resume_retries_only_failed_section(self):
        (self.data / "site1.html").unlink()
        offers, log = run(self.sources, output=self.output)
        self.assertEqual(len(offers), 2)
        self.assertEqual(log[1]["status"], "error")
        (self.data / "site1.html").write_bytes(self.html)
        with patch("run_train.process_section", wraps=process_section) as parse:
            offers, log = run(self.sources, output=self.output, resume=True)
            self.assertEqual(parse.call_count, 1)
        self.assertEqual([r["site_id"] for r in offers], ["site0", "site1", "site2"])
        self.assertTrue(all(r["status"] == "ok" for r in log))
        before = self.output.read_bytes()
        run(self.sources, output=self.output, resume=True)
        self.assertEqual(before, self.output.read_bytes())

    def test_resume_after_interrupt_and_rebuild_csv(self):
        def interrupted(section):
            if section["site_id"] == "site1":
                raise KeyboardInterrupt()
            return process_section(section)

        with patch("run_train.process_section", side_effect=interrupted):
            with self.assertRaises(KeyboardInterrupt):
                run(self.sources, output=self.output)
        with self.output.open(encoding="utf-8", newline="") as file:
            self.assertEqual(len(list(csv.DictReader(file))), 1)

        # Имитируем остановку между записью checkpoint и CSV.
        self.output.write_text("unfinished", encoding="utf-8")
        offers, _ = run(self.sources, output=self.output, resume=True)
        self.assertEqual(len(offers), 3)
        with self.output.open(encoding="utf-8", newline="") as file:
            self.assertEqual(len(list(csv.DictReader(file))), 3)

    def test_changed_manifest_requires_restart(self):
        run(self.sources, output=self.output)
        self.rows[0]["section_name"] = "Other"
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, "--restart"):
            run(self.sources, output=self.output, resume=True)
        offers, _ = run(self.sources, output=self.output, restart=True)
        self.assertEqual(offers[0]["section_name"], "Other")

    def test_bad_locator_and_empty_section_do_not_stop_run(self):
        self.rows[0]["section_locator"] = "not json"
        empty = b'<div></div>'
        (self.data / "site1.html").write_bytes(empty)
        self.rows[1]["sha256"] = hashlib.sha256(empty).hexdigest()
        self.rows[1]["section_locator"] = json.dumps({"root": "div", "rows": "p"})
        self.write_manifest()
        offers, log = run(self.sources)
        self.assertEqual([r["site_id"] for r in offers], ["site2"])
        self.assertEqual([r["status"] for r in log], ["error", "error", "ok"])
        self.assertIn("локатора", log[0]["error"])
        self.assertIn("не найдено", log[1]["error"])


if __name__ == "__main__":
    unittest.main()

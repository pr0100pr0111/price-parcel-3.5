import csv
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from run_train import run, process_section, source_sections
from adapter import parse_section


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


        self.output.write_text("unfinished", encoding="utf-8")
        offers, _ = run(self.sources, output=self.output, resume=True)
        self.assertEqual(len(offers), 3)
        with self.output.open(encoding="utf-8", newline="") as file:
            self.assertEqual(len(list(csv.DictReader(file))), 3)

    def test_checkpoint_stores_sections_independently_and_resumes(self):
        def interrupted(section):
            if section["site_id"] == "site1":
                raise KeyboardInterrupt()
            return process_section(section)

        with patch("run_train.process_section", side_effect=interrupted):
            with self.assertRaises(KeyboardInterrupt):
                run(self.sources, output=self.output)
        checkpoint = self.root / "result_checkpoint.json"
        journal = self.root / "result_checkpoint_sections"
        snapshot = json.loads(checkpoint.read_text(encoding="utf-8"))
        self.assertEqual(snapshot["results"], {})
        self.assertEqual([p.name for p in journal.glob("*.json")], ["0.json"])
        (journal / "1.json.tmp").write_text('{"incomplete":', encoding="utf-8")
        offers, _ = run(self.sources, output=self.output, resume=True)
        self.assertEqual([row["site_id"] for row in offers], ["site0", "site1", "site2"])
        with self.output.open(encoding="utf-8", newline="") as stream:
            self.assertEqual(len(list(csv.DictReader(stream))), 3)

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


class FinalInputsTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.manifest = self.root / "evaluation_sources.csv"
        self.output = self.root / "predictions.csv"
        self.html = b"<table><tr><td>Repair</td><td>100 RUB</td></tr></table>"
        (self.root / "a.html").write_bytes(self.html)
        self.rows = []
        for split, section in (("train", "First"), ("train", "Second"), ("holdout", "Third  ")):
            self.rows.append(dict(site_id="site", split=split, url="https://example.org/",
                                  section_name=section, section_locator='{"root":"table"}',
                                  archive_path="a.html", sha256=hashlib.sha256(self.html).hexdigest()))
        self.save()

    def save(self):
        with self.manifest.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(self.rows[0]))
            w.writeheader()
            w.writerows(self.rows)

    def test_split_and_same_url(self):
        train, _ = run(self.manifest, root=self.root)
        holdout, _ = run(self.manifest, split="holdout", root=self.root)
        all_rows, _ = run(self.manifest, split="all", root=self.root)
        self.assertEqual(len(train), 2)
        self.assertEqual(len(holdout), 1)
        self.assertEqual(all_rows, train + holdout)
        self.assertEqual(holdout[0]["section_name"], "Third  ")
        self.assertEqual(holdout[0]["split"], "holdout")

    def test_reject_duplicate_section(self):
        self.rows.append(self.rows[0].copy())
        self.save()
        with self.assertRaisesRegex(ValueError, "Повтор"):
            source_sections(self.manifest, root=self.root)

    def test_changed_html_after_success(self):
        run(self.manifest, output=self.output, root=self.root)
        before = self.output.read_bytes()
        (self.root / "a.html").write_bytes(self.html + b" ")
        with self.assertRaisesRegex(ValueError, "--restart"):
            run(self.manifest, output=self.output, root=self.root, resume=True)
        self.assertEqual(before, self.output.read_bytes())

    def test_changed_locator_after_success(self):
        run(self.manifest, output=self.output, root=self.root)
        self.rows[0]["section_locator"] = json.dumps({"root": "div"})
        self.save()
        with self.assertRaisesRegex(ValueError, "--restart"):
            run(self.manifest, output=self.output, root=self.root, resume=True)

    def test_service_column(self):
        html = """<table><tr><th>Симптом</th><th>Что проверяем</th><th>Вид работы</th><th>Цена</th></tr>
        <tr><td>Телефон греется</td><td>Разъём</td><td>Замена контроллера</td><td>1000 руб.</td></tr></table>"""
        rows = parse_section(html.encode(), "test", "train", "https://example.org/", "Price", {"root": "table", "start": 1})
        self.assertEqual(rows[0]["service_name"], "Замена контроллера")
        self.assertEqual(rows[0]["amount"], "1000")

    def test_card_parts_condition_without_duration(self):
        html = """<div><article><b>Замена камеры</b><span>30 мин</span><span>1500 руб.</span>
        <span>Запчасти оплачиваются отдельно</span><span>Уточнить цену</span></article></div>"""
        rows = parse_section(html.encode(), "test", "train", "https://example.org/", "Price",
                             {"root": "div", "rows": "article"})
        self.assertEqual(rows[0]["condition"], "Запчасти оплачиваются отдельно")
        self.assertEqual(rows[0]["amount"], "1500")


if __name__ == "__main__":
    unittest.main()

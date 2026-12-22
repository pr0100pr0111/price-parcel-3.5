import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from priceparcel.evaluation import write_csv, REQUIRED
from test_evaluation import row
from priceparcel.review import compare_reviews


class WorkflowTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "priceparcel", *map(str, args)], capture_output=True, text=True
        )

    def test_cli_reports_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            g = tmp / "gold.csv"
            p = tmp / "pred.csv"
            out = tmp / "out"
            write_csv(g, [row()], REQUIRED + ["raw_text", "labeled_by"])
            write_csv(p, [], REQUIRED)
            result = self.run_cli(
                "evaluate",
                "--gold",
                g,
                "--prediction",
                f"a={p}",
                "--prediction",
                f"b={p}",
                "--out",
                out,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            rows = list(
                csv.DictReader(
                    (out / "metrics_by_site.csv").read_text(encoding="utf-8-sig").splitlines()
                )
            )
            self.assertEqual(len(rows), 2)
            self.assertTrue(all(r["recall"] == "0.0" for r in rows))
            again = self.run_cli("evaluate", "--gold", g, "--prediction", f"a={p}", "--out", out)
            self.assertNotEqual(again.returncode, 0)

    def test_review_forms_are_blind_and_not_completed(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            g = tmp / "gold.csv"
            out = tmp / "review"
            write_csv(
                g,
                [dict(row(), row_order=str(i)) for i in range(1, 10)],
                REQUIRED + ["raw_text", "labeled_by"],
            )
            result = self.run_cli("review-sample", "--gold", g, "--out", out)
            self.assertEqual(result.returncode, 0, result.stderr)
            manifest = json.loads((out / "sample_manifest.json").read_text())
            self.assertEqual(manifest["sample"], 3)
            rows = list(
                csv.DictReader(
                    (out / "review_coord.csv").read_text(encoding="utf-8-sig").splitlines()
                )
            )
            self.assertTrue(all(r["variant_order"] == r["variant_count"] == "1" for r in rows))
            self.assertTrue(all(not r["amount"] and not r["service_name"] for r in rows))
            with self.assertRaises(ValueError):
                compare_reviews(out)
            for file, reviewer in [("review_coord.csv", "coord"), ("review_u05.csv", "u05")]:
                for r in rows:
                    r.update(
                        service_name="Диагностика",
                        price_type="free",
                        amount="0",
                        currency="RUB",
                        unit="услуга",
                        reviewer=reviewer,
                        checked="true",
                    )
                write_csv(out / file, rows, list(rows[0]))
            self.assertEqual(compare_reviews(out), 0)

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from collections import Counter
import requests
from bs4 import BeautifulSoup
from collector import collector
from priceparcel.archive import pages, GOLD, PRED, read, section, raw, digest
from priceparcel.evaluation import evaluate, match_rows, validate
from priceparcel.offers import extract
from priceparcel.approval import check_coverage
from priceparcel.batch import run


class Contract(unittest.TestCase):
    def test_hashes_sections_and_outputs(self):
        manifest = pages()
        registry = {r["url"]: r for r in read("data/sources.csv") if r["status"] == "downloaded"}
        self.assertEqual(len(manifest), 23)
        self.assertEqual(len(set(x["site_id"] for x in manifest)), 19)
        draft = read("review/draft.csv", GOLD)
        self.assertTrue(all(x["labeled_by"] == "AI_DRAFT" for x in draft))
        outputs = {m: read("data/predictions_" + m.lower() + ".csv", PRED) for m in "AB"}
        for p in manifest:
            self.assertEqual(registry[p["url"]]["sha256"], p["sha256"])
            box, rows = section(p)
            excerpt = {str(i): raw(row) for i, row in enumerate(rows, 1)}
            self.assertEqual(
                {x["row_order"]: x["raw_text"] for x in draft if x["url"] == p["url"]}, excerpt
            )
            for m in "AB":
                actual = list(extract(p, box, rows, m))
                self.assertEqual(actual, [r for r in outputs[m] if r["url"] == p["url"]])
                self.assertTrue(all(x["raw_text"] == excerpt[x["row_order"]] for x in actual))
                self.assertFalse(any(set(validate(x)) - {"suspicious_amount"} for x in actual))

    def test_review_blocks_draft(self):
        with self.assertRaises(ValueError):
            check_coverage(read("review/draft.csv", GOLD))

    def test_matching_order(self):
        draft = read("review/draft.csv", GOLD)
        gs = [r for r in draft if r["site_id"] == "click_s" and r["row_order"] == "2"]
        self.assertEqual(match_rows(gs, gs), {0: 0, 1: 1})
        self.assertEqual(match_rows(gs, gs[::-1]), {0: 1, 1: 0})

    def test_denominators(self):
        row = read("review/draft.csv")[2]
        site, s, e, x = evaluate([row], [row, dict(row, amount="999")], "A")
        self.assertEqual(site[0]["amount_precision"], 0.5)
        self.assertEqual(site[0]["amount_recall"], 1)
        self.assertEqual(site[0]["exact_row_precision"], 0.5)
        self.assertEqual(site[0]["exact_row_recall"], 1)

    def test_html_rules(self):
        box = BeautifulSoup(
            "<table><tr><th>Услуга</th><th>Цена</th></tr><tr><td>Диагностика</td><td>Бесплатно при ремонте</td></tr><tr><td></td><td></td></tr><tr><td>Экран</td><td><del>2500 ₽</del> от 2000 ₽</td></tr><tr><td>Установка</td><td>по запросу</td></tr><tr><td>Замена</td><td>1500–3500 руб.</td></tr></table>",
            "html.parser",
        ).table
        for method in "AB":
            rows = list(extract(pages()[0], box, box.select("tr")[1:], method))
            self.assertEqual([x["row_order"] for x in rows], ["1", "3", "4", "5"])
            self.assertEqual(
                [x["price_type"] for x in rows], ["cond_free", "from", "missing", "range"]
            )
            self.assertEqual(rows[1]["amount"], "2000")
            self.assertIn("2500", rows[1]["raw_text"])
            self.assertEqual(rows[3]["amount_max"], "3500")

    def test_resume_cache(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(run(Path(d), limit=2), 2)
            self.assertEqual(run(Path(d), limit=3), 1)
            self.assertEqual(run(Path(d), limit=3), 0)

    def test_restart_manifest(self):
        tests = read("data/restart_checks.csv")
        self.assertEqual(len(tests), 8)
        for t in tests:
            self.assertEqual(t["identical"], "True")
            self.assertEqual(t["continuous_sha256"], t["resumed_sha256"])
            self.assertEqual(
                t["continuous_sha256"],
                digest(Path("data/predictions_" + t["method"].lower() + ".csv").read_bytes()),
            )

    def test_collection_resume(self):
        _, sites = collector.load_sites()
        self.assertEqual(len(sites), 23)
        with tempfile.TemporaryDirectory(dir=".") as folder:
            root = Path(folder).resolve()
            mapping = {x["url"]: x for x in sites}
            calls = []

            def get(url, timeout):
                if len(calls) == 8 and not resumed:
                    raise KeyboardInterrupt
                calls.append(url)
                res = requests.Response()
                res._content = Path(mapping[url]["archive_path"]).read_bytes()
                res.url = url
                res.status_code = 200
                res.headers["Content-Type"] = "text/html"
                return res

            with (
                patch.multiple(
                    collector,
                    DATA_DIR=root,
                    HTML_DIR=root / "html",
                    STATE_DB=root / "db",
                    SOURCES_CSV=root / "list.csv",
                ),
                patch.object(requests.Session, "get", side_effect=get),
                patch("sys.argv", ["collector", "--delay", "0"]),
                patch("builtins.print"),
            ):
                resumed = False
                with self.assertRaises(KeyboardInterrupt):
                    collector.main()
                resumed = True
                self.assertEqual(collector.main(), 0)
                self.assertEqual(collector.main(), 0)
            self.assertEqual(Counter(calls), Counter(mapping.keys()))
            for r in read(root / "list.csv"):
                self.assertEqual(
                    digest(Path(r["archive_path"]).read_bytes()), mapping[r["url"]]["sha256"]
                )

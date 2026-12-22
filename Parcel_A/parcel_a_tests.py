import csv
import tempfile
import unittest
from pathlib import Path

from parcel import FIELDS, EXTRA, parse_html, write_csv
from normalization import normalize_amount


def parse(html, **kwargs):
    options = dict(
        site_id="demo",
        split="train",
        url="https://example.org/price#section",
        section_name="Смартфоны",
    )
    options.update(kwargs)
    return parse_html(html, **options)


class ParserTests(unittest.TestCase):
    def test_exact(self):
        r = parse("<p>Замена экрана - 3 500 руб.</p>")[0]
        self.assertEqual(
            (r["service_name"], r["price_type"], r["amount"], r["currency"]),
            ("Замена экрана", "exact", "3500", "RUB"),
        )

    def test_from(self):
        r = parse("<p>Ремонт - от 2\u202f500 ₽</p>")[0]
        self.assertEqual((r["price_type"], r["amount"]), ("from", "2500"))

    def test_range(self):
        r = parse("<p>Ремонт - 2000-3500 руб.</p>")[0]
        self.assertEqual((r["price_type"], r["amount"], r["amount_max"]), ("range", "2000", "3500"))

    def test_range_with_currency(self):
        r = parse("<p>Ремонт - от 2000 ₽ до 3500 ₽</p>")[0]
        self.assertEqual((r["price_type"], r["amount"], r["amount_max"]), ("range", "2000", "3500"))

    def test_decimal(self):
        self.assertEqual(normalize_amount("1 234,50"), "1234.50")
        self.assertEqual(parse("<p>Ремонт - 1500,50 ₽</p>")[0]["amount"], "1500.50")

    def test_free(self):
        r = parse("<p>Диагностика - бесплатно</p>")[0]
        self.assertEqual((r["price_type"], r["amount"]), ("free", "0"))

    def test_conditional_zero(self):
        r = parse("<p>Диагностика - 0 руб. при ремонте</p>")[0]
        self.assertEqual(
            (r["price_type"], r["amount"], r["condition"]), ("cond_free", "0", "при ремонте")
        )

    def test_on_request(self):
        r = parse("<p>Ремонт - по запросу</p>")[0]
        self.assertEqual((r["price_type"], r["amount"]), ("missing", ""))

    def test_upper_bound_not_exact(self):
        r = parse("<p>Ремонт - до 5000 ₽</p>")[0]
        self.assertEqual(r["price_type"], "missing")
        self.assertIn("unsupported_upper_bound", r["warnings"])

    def test_row_order(self):
        rows = parse(
            "<table><tr><th>Услуга</th><th>Цена</th></tr><tr><td>Экран</td><td>1000 ₽</td></tr><tr><td>Камера</td><td></td></tr><tr><td>Аккумулятор</td><td>0 ₽</td></tr></table>"
        )
        self.assertEqual([r["row_order"] for r in rows], [1, 2, 3])
        self.assertEqual([r["amount"] for r in rows], ["1000", "", "0"])

    def test_model_number(self):
        r = parse("<p>Замена дисплея iPhone 15 - 3000 ₽</p>")[0]
        self.assertEqual((r["service_name"], r["amount"]), ("Замена дисплея iPhone 15", "3000"))

    def test_model_heading(self):
        r = parse("<h2>iPhone 15 Pro</h2><p>Замена экрана - 5000 ₽</p>")[0]
        self.assertIn("iPhone 15 Pro", r["service_name"])

    def test_variants(self):
        rows = parse("<p>Замена экрана без разборки 1000 ₽ / с разборкой 2000 ₽</p>")
        self.assertEqual([r["row_order"] for r in rows], [1, 1])
        self.assertEqual(
            [r["service_name"] for r in rows],
            ["Замена экрана (без разборки)", "Замена экрана (с разборкой)"],
        )
        self.assertEqual([r["amount"] for r in rows], ["1000", "2000"])

    def test_cell_variants(self):
        rows = parse(
            "<table><tr><td>Ремонт</td><td>без разборки 1000 ₽ / с разборкой 2000 ₽</td></tr></table>"
        )
        self.assertEqual(
            [r["service_name"] for r in rows], ["Ремонт (без разборки)", "Ремонт (с разборкой)"]
        )

    def test_header_variants(self):
        rows = parse(
            "<table><tr><th>Услуга</th><th>Цена без разборки, руб.</th><th>Цена с разборкой, руб.</th></tr><tr><td>Ремонт</td><td>1000</td><td>2000</td></tr></table>"
        )
        self.assertEqual(
            [r["service_name"] for r in rows], ["Ремонт (без разборки)", "Ремонт (с разборкой)"]
        )
        self.assertEqual([r["row_order"] for r in rows], [1, 1])

    def test_paid_alternative(self):
        rows = parse("<p>Диагностика - бесплатно при ремонте, при отказе 500 ₽</p>")
        self.assertEqual(
            [(r["price_type"], r["amount"], r["condition"]) for r in rows],
            [("cond_free", "0", "при ремонте"), ("exact", "500", "при отказе")],
        )
        self.assertEqual([r["row_order"] for r in rows], [1, 1])

    def test_old_price(self):
        r = parse("<p>Ремонт - <del>5000 ₽</del> <b>3500 ₽</b></p>")[0]
        self.assertEqual(r["amount"], "3500")
        self.assertIn("5000 ₽", r["raw_text"])
        r = parse("<p>Ремонт - <b>3500 ₽</b> <s>5000 ₽</s></p>")[0]
        self.assertEqual(r["amount"], "3500")

    def test_old_class(self):
        r = parse('<p>Ремонт - <span class="old-price">5000 ₽</span> <b>3500 ₽</b></p>')[0]
        self.assertEqual(r["amount"], "3500")

    def test_footnote(self):
        r = parse("<p>Ремонт - 3500 ₽*</p><p>* При наличии детали</p>")[0]
        self.assertIn("При наличии детали", r["condition"])
        self.assertIn("При наличии детали", r["raw_text"])

    def test_unit(self):
        r = parse("<p>Настройка - 1000 ₽/час</p>")[0]
        self.assertEqual(r["unit"], "час")
        self.assertEqual(r["condition"], "")

    def test_adjacent(self):
        rows = parse(
            "<div>Замена экрана</div><div>2500 ₽</div><p>Замена камеры</p><p>Ремонт платы - 1000 ₽</p>"
        )
        self.assertEqual([r["row_order"] for r in rows], [1, 2, 3])
        self.assertEqual([r["amount"] for r in rows], ["2500", "", "1000"])

    def test_noise(self):
        self.assertEqual(
            parse(
                "<p>Гарантия - 30 дней</p><p>Телефон: +7 900 000 00 00</p><script>Ремонт - 10 ₽</script>"
            ),
            [],
        )

    def test_selector(self):
        rows = parse(
            '<div id="phones"><p>Экран - 1000 ₽</p></div><div><p>Ноутбук - 2000 ₽</p></div>',
            section_selector="#phones",
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["service_name"], "Экран")

    def test_bad_selector(self):
        with self.assertRaises(ValueError):
            parse("<p>Ремонт - 100 ₽</p>", section_selector="#missing")

    def test_metadata(self):
        r = parse("<p>Ремонт - 100 ₽</p>", split="holdout")[0]
        self.assertEqual(
            (r["site_id"], r["split"], r["url"], r["section_name"]),
            ("demo", "holdout", "https://example.org/price", "Смартфоны"),
        )

    def test_invalid_split(self):
        with self.assertRaises(ValueError):
            parse("", split="test")

    def test_header_currency(self):
        rows = parse(
            "<table><tr><th>Услуга</th><th>Цена, руб.</th><th>Срок</th></tr><tr><td>Ремонт</td><td>3000</td><td>30</td></tr></table>"
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["amount"], rows[0]["currency"]), ("3000", "RUB"))

    def test_currency_does_not_leak(self):
        rows = parse(
            "<table><tr><th>Услуга</th><th>Цена, руб.</th></tr><tr><td>Ремонт</td><td>3000</td></tr></table><table><tr><td>Камера</td><td>500</td></tr></table>"
        )
        self.assertEqual(rows[1]["amount"], "")

    def test_encoding(self):
        self.assertEqual(
            parse('<meta charset="windows-1251"><p>Ремонт - 500 руб.</p>'.encode("cp1251"))[0][
                "amount"
            ],
            "500",
        )

    def test_negative(self):
        self.assertIn("negative_amount", parse("<p>Ремонт - -100 ₽</p>")[0]["warnings"])

    def test_reversed_range(self):
        self.assertIn("reversed_range", parse("<p>Ремонт - 3500-2000 ₽</p>")[0]["warnings"])

    def test_repeated_rows_not_deleted(self):
        rows = parse("<p>Экран - 1000 ₽</p><p>Экран - 1000 ₽</p>")
        self.assertEqual([r["row_order"] for r in rows], [1, 2])

    def test_csv(self):
        rows = parse("<p>Экран - по запросу</p><p>Диагностика - 0 ₽</p>")
        with tempfile.TemporaryDirectory() as d:
            file = Path(d) / "result.csv"
            write_csv(rows, file)
            with file.open(encoding="utf-8", newline="") as f:
                reader = csv.DictReader(f)
                self.assertEqual(reader.fieldnames, FIELDS + EXTRA)
                self.assertEqual([r["amount"] for r in reader], ["", "0"])

    def test_template(self):
        with tempfile.TemporaryDirectory() as d:
            template = Path(d) / "template.csv"
            output = Path(d) / "output.csv"
            template.write_text(",".join(reversed(FIELDS)) + "\n", encoding="utf-8")
            write_csv(parse("<p>Ремонт - 500 ₽</p>"), output, template)
            self.assertEqual(
                output.read_text(encoding="utf-8").splitlines()[0], ",".join(reversed(FIELDS))
            )

    def test_selected_table_row(self):
        rows = parse(
            '<table><tr id="r"><td>Ремонт</td><td>100 ₽</td></tr></table>', section_selector="#r"
        )
        self.assertEqual((rows[0]["service_name"], rows[0]["amount"]), ("Ремонт", "100"))

    def test_model_after_price(self):
        rows = parse(
            "<table><tr><th>Услуга</th><th>Цена</th><th>Модель</th></tr><tr><td>Замена</td><td>100 ₽</td><td>iPhone 15</td></tr></table>"
        )
        self.assertEqual(rows[0]["service_name"], "Замена iPhone 15")

    def test_inline_fragments(self):
        rows = parse("<div><span>Замена экрана</span><span>3500 ₽</span></div>")
        self.assertEqual((rows[0]["service_name"], rows[0]["amount"]), ("Замена экрана", "3500"))

    def test_duplicate_in_row(self):
        rows = parse("<p>Ремонт - 100 ₽ / 100 ₽</p>")
        self.assertEqual(len(rows), 1)
        self.assertIn("duplicate_in_row_removed", rows[0]["warnings"])

    def test_duplicate_between_rows(self):
        rows = parse("<p>Ремонт - 100 ₽</p><p>Ремонт - 100 ₽</p>")
        self.assertEqual(len(rows), 2)
        self.assertIn("possible_duplicate", rows[1]["warnings"])

    def test_footnote_markers(self):
        rows = parse("<p>Ремонт - 100 ₽**</p><p>* Условие 1</p><p>** Условие 2</p>")
        self.assertIn("Условие 2", rows[0]["condition"])
        self.assertNotIn("Условие 1", rows[0]["condition"])

    def test_invalid_url_warning(self):
        rows = parse("<p>Ремонт - 100 ₽</p>", url="not-a-url")
        self.assertIn("invalid_url", rows[0]["warnings"])

    def test_collection_date(self):
        rows = parse("<p>Ремонт - 100 ₽</p>", collected_at="2026-12-16")
        self.assertEqual(rows[0]["collected_at"], "2026-12-16")


if __name__ == "__main__":
    unittest.main()

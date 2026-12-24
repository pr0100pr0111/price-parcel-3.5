import unittest

from parsers.parser_b.parse_tables import FIELDS, parse_prices


class PriceTableTests(unittest.TestCase):
    def parse(self, html, **kwargs):
        return [
            dict(zip(FIELDS, row))
            for row in parse_prices(
                html, "https://example.com/price", site_id="example", split="train",
                section_name="Ремонт", locator="table", **kwargs,
            )
        ]

    def test_unclosed_row_and_duration(self):
        rows = self.parse("""
            <table><thead><tr><th>Услуга</th><th>Цена</th><th>Срок</th></tr></thead>
            <tr><td>Диагностика</td><td>Бесплатно</td><td>от 1 часа</td>
            <tr><td>Замена</td><td>1100* р.</td><td>от 2 часов</td></tr></table>
        """, footnote="*Указана стоимость работ без стоимости запчасти.")
        self.assertEqual(
            [(r["row_order"], r["price_type"], r["condition"]) for r in rows],
            [(1, "free", ""), (2, "exact", "Без стоимости запчасти")],
        )
        self.assertIn("от 1 часа", rows[0]["raw_text"])

    def test_variants_keep_one_source_position(self):
        rows = self.parse("""
            <table>
              <tr><td>Замена матрицы*</td><td>1400/1800 р.</td></tr>
              <tr><td>Замена корпуса</td><td>1100/1400 р. (без расклейки/с расклейкой)</td></tr>
            </table>
        """, footnote="*Без стоимости запчасти")
        self.assertEqual(
            [(r["row_order"], r["service_name"], r["amount"], r["condition"]) for r in rows],
            [(1, "Замена матрицы (вариант 1)", "1400", "Без стоимости запчасти"),
             (1, "Замена матрицы (вариант 2)", "1800", "Без стоимости запчасти"),
             (2, "Замена корпуса (без расклейки)", "1100", "без расклейки"),
             (2, "Замена корпуса (с расклейкой)", "1400", "с расклейкой")],
        )
        self.assertTrue(all(r["price_type"] == "exact" and not r["amount_max"] for r in rows))

    def test_paid_diagnostic_and_free_with_repair(self):
        rows = self.parse("""<table><tr><td>Диагностика (в случае ремонта бесплатно)</td>
                           <td>от 500 руб.</td></tr></table>""")
        self.assertEqual([(r["service_name"], r["price_type"], r["amount"], r["condition"]) for r in rows],
                         [("Диагностика (при ремонте)", "cond_free", "0", "при ремонте"),
                          ("Диагностика (без ремонта)", "from", "500", "без ремонта")])

    def test_unmarked_footnote_applies_to_section(self):
        rows = self.parse("""
            <div><table><tr><td>Замена</td><td>500 ₽</td></tr></table>
            <p class="footnote">Без стоимости запчасти</p></div>
        """)
        self.assertEqual(rows[0]["condition"], "Без стоимости запчасти")


if __name__ == "__main__":
    unittest.main()

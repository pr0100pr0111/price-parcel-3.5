import unittest
from priceparcel.evaluation import evaluate, validate, check_gold


def row(name="Диагностика", site="one", amount="0", **kwargs):
    return dict(
        site_id=site,
        split="holdout",
        url=f"https://{site}.ru/price",
        section_name="Телефоны",
        row_order="1",
        service_name=name,
        price_type="free",
        amount=amount,
        amount_max="",
        currency="RUB",
        unit="услуга",
        condition="",
        raw_text=name,
        labeled_by="test",
        **kwargs,
    )


class EvaluationTests(unittest.TestCase):
    def test_duplicate_is_false_positive(self):
        g = row()
        m, _, errors, _ = evaluate([g], [g, g], "a")
        self.assertEqual(m[0]["precision"], 0.5)
        self.assertEqual(m[0]["recall"], 1)
        self.assertEqual(len(errors), 1)

    def test_empty_method_includes_all_sites(self):
        g = [row(site="one"), row(site="two")]
        m, s, _, _ = evaluate(g, [], "a")
        self.assertEqual(len(m), 2)
        self.assertEqual(s[0]["recall"], 0)

    def test_price_does_not_affect_matching(self):
        g = row()
        p = dict(g, amount="500", price_type="exact")
        m, _, _, _ = evaluate([g], [p], "a")
        self.assertEqual(m[0]["recall"], 1)
        self.assertEqual(m[0]["exact_row_acc"], 0)

    def test_missing_is_not_zero(self):
        g = dict(row(), price_type="missing", amount="", currency="")
        p = dict(g, amount="0")
        m, _, _, _ = evaluate([g], [p], "a")
        self.assertEqual(m[0]["amount_acc"], 0)
        self.assertEqual(m[0]["exact_row_acc"], 0)

    def test_sections_are_separate(self):
        g = [row(), dict(row(), section_name="Планшеты")]
        m, _, _, _ = evaluate(g, [row()], "a")
        self.assertEqual(m[0]["recall"], 0.5)

    def test_one_gold_row_is_counted_once(self):
        g = [row("Замена аккумулятора"), row("Замена дисплея")]
        m, _, _, _ = evaluate(g, [g[0]], "a")
        self.assertEqual(m[0]["tp"], 1)

    def test_macro_is_not_micro(self):
        g = [row(site="one")] + [dict(row(site="two"), row_order=str(i)) for i in range(1, 10)]
        _, s, _, _ = evaluate(g, [g[0]], "a")
        self.assertEqual(s[0]["recall"], 0.1)
        self.assertEqual(s[0]["macro_recall"], 0.5)

    def test_currency_unit_conditions_required_for_exact(self):
        g = row()
        for field, value in [("currency", "USD"), ("unit", "час"), ("condition", "при ремонте")]:
            m, _, _, _ = evaluate([g], [dict(g, **{field: value})], "a")
            self.assertEqual(m[0]["exact_row_acc"], 0)

    def test_invalid_amounts(self):
        for v in ["NaN", "inf", "мусор", "-1"]:
            self.assertTrue(validate(dict(row(), amount=v)))
        self.assertTrue(validate(dict(row(), amount="")))

    def test_range_preserves_upper_bound(self):
        g = dict(row(), price_type="range", amount="1000", amount_max="2000")
        p = dict(g, amount_max="3000")
        m, _, _, _ = evaluate([g], [p], "a")
        self.assertEqual(m[0]["amount_max_acc"], 0)
        self.assertEqual(m[0]["exact_row_acc"], 0)

    def test_gold_duplicates_rejected(self):
        with self.assertRaises(ValueError):
            check_gold([row(), row()])

    def test_outside_annotated_sections_reported(self):
        m, _, _, ex = evaluate([row()], [dict(row(), section_name="Не размечен")], "a")
        self.assertEqual(m[0]["recall"], 0)
        self.assertEqual(len(ex), 1)

    def test_split_mismatch_rejected(self):
        with self.assertRaises(ValueError):
            evaluate([row()], [dict(row(), split="train")], "a")

    def test_typo_matches_but_name_is_incorrect(self):
        m, _, _, _ = evaluate([row()], [dict(row(), service_name="Диагностка")], "a")
        self.assertEqual(m[0]["recall"], 1)
        self.assertEqual(m[0]["name_acc"], 0)

    def test_url_path_case_is_preserved(self):
        g = row()
        p = dict(g, url=g["url"].replace("/price", "/Price"))
        _, _, _, ex = evaluate([g], [p], "a")
        self.assertEqual(len(ex), 1)


if __name__ == "__main__":
    unittest.main()

"""Проверки новых правил на минимальных воспроизводимых HTML-фрагментах."""
import unittest
from experiments.parser_a_v150.parcel import parse_html
from experiments.ab_benchmark.parser_B.parse_tables_next import FIELDS, parse_prices

ASC = '''<div id="prices"><div class="row"><span itemprop="name">Замена экрана</span>
  <span itemprop="price">790</span><span>от 40 мин</span></div></div>'''
PEDANT = '''<div id="prices"><div class="service"><span class="service__name">Диагностика</span>
  <span class="price__value"></span></div></div>'''
LOCATOR = {"root": "#prices", "rows": ":scope > div"}

class ExperimentalParserTests(unittest.TestCase):
    def test_a_marked_price_without_currency(self):
        rows = parse_html(ASC, 'asc', 'train', 'https://example.org/a', 'Ремонт', locator=LOCATOR)
        self.assertEqual((rows[0]['price_type'], rows[0]['amount']), ('exact', '790'))

    def test_a_unmarked_number_not_assumed_money(self):
        html = ASC.replace('itemprop="price"', 'class="duration"')
        rows = parse_html(html, 'example', 'train', 'https://example.org/a', 'Ремонт', locator=LOCATOR)
        self.assertEqual(rows[0]['price_type'], 'missing')

    def test_b_asc_marked_price_and_empty_pedant(self):
        def parse(html, site):
            return [dict(zip(FIELDS, r)) for r in parse_prices(html, 'https://example.org/a', site_id=site,
                    split='train', section_name='Ремонт', locator=LOCATOR)]
        a, b = parse(ASC, 'asc')[0], parse(PEDANT, 'pedant')[0]
        self.assertEqual((a['price_type'], a['amount']), ('exact', '790'))
        self.assertEqual((b['price_type'], b['amount'], b['currency']), ('missing', '', ''))

class ProductionBlockTests(unittest.TestCase):
    def test_from_split_by_html_comment(self):
        from Parcel_A.parcel import parse_html as production_parse
        html = '<div id="x"><div class="row"><span>Замена экрана</span><span>от</span><!-- comment --><span>2 990 ₽</span></div></div>'
        rows = production_parse(html, 'example', 'train', 'https://example.org/a', 'Ремонт', locator={'root':'#x','rows':'.row'})
        self.assertEqual((rows[0]['price_type'], rows[0]['amount']), ('from', '2990'))

if __name__ == '__main__':
    unittest.main()

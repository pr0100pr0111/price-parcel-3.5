import importlib.util
from pathlib import Path
import unittest

spec=importlib.util.spec_from_file_location('order_fix',Path(__file__).resolve().parents[1]/'scripts/fix_u02_benchmark_order.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)


class BenchmarkOrderTests(unittest.TestCase):
    def setUp(self):
        self.rows=[dict(site_id='site',split='train',url=f'https://example.org/{i}',section_name='Section',encoding='utf-8',page_id=str(i)) for i in range(3)]
        self.queue=[dict(self.rows[i],rank=str(rank)) for rank,i in enumerate([2,0,1],1)]

    def test_orders_records_without_losing_metadata_or_changing_source(self):
        before=[dict(r) for r in self.rows]
        ordered=module.ordered_rows(self.rows,self.queue)
        self.assertEqual([r['page_id'] for r in ordered],['2','0','1'])
        self.assertEqual(self.rows,before)
        self.assertTrue(all(r['encoding']=='utf-8' for r in ordered))

    def test_missing_and_duplicate_sections_rejected(self):
        with self.assertRaises(ValueError):module.ordered_rows(self.rows,self.queue[:2])
        with self.assertRaises(ValueError):module.ordered_rows(self.rows,[self.queue[0]]*3)

    def test_inconsistent_rank_rejected(self):
        self.queue[1]['rank']='9'
        with self.assertRaises(ValueError):module.ordered_rows(self.rows,self.queue)

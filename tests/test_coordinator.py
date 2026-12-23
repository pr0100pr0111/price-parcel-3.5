import unittest
from priceparcel.evaluation import evaluate
from priceparcel.quality import gold_readiness
from priceparcel.restart import compare_runs
from test_evaluation import row


class CoordinatorTests(unittest.TestCase):
    def test_precision_and_recall_for_fields_and_rows(self):
        a, b = row(), dict(row(),row_order='2')
        p = dict(b,amount='500',price_type='exact')
        sites, summaries, _, _ = evaluate([a,b],[a,p,a],'A')
        m=sites[0]
        self.assertAlmostEqual(m['amount_precision'],1/3)
        self.assertEqual(m['amount_recall'],.5)
        self.assertAlmostEqual(m['exact_row_precision'],1/3)
        self.assertEqual(m['exact_row_recall'],.5)
        self.assertAlmostEqual(summaries[0]['macro_exact_row_precision'],1/3)

    def test_exact_variants_remain_matched(self):
        a= row('Замена экрана (с разборкой)')
        b= row('Замена экрана (без разборки)')
        m,_,_,_=evaluate([a,b],[b,a],'A')
        self.assertEqual(m[0]['exact_row_recall'],1)

    def test_review_ready_is_not_human_confirmed(self):
        draft=dict(row(),annotation_status='needs_human_review',labeled_by='u01_draft_unconfirmed')
        result=gold_readiness([draft],{'sites':[{'site_id':'one','split':'holdout','ownership_verified':False}]})
        self.assertFalse(result['ready'])
        self.assertEqual(result['confirmed_rows'],0)

    def test_restart_order_independent_and_changed_records(self):
        a,b=row(),dict(row(),row_order='2')
        self.assertTrue(compare_runs([a,b],[b,a])['passed'])
        result=compare_runs([a,b],[a,dict(b,amount='100')])
        self.assertFalse(result['passed'])
        self.assertEqual(result['changed_rows'],1)
        self.assertEqual(result['lost_rows'],0)
        self.assertEqual(compare_runs([a,b],[a])['lost_rows'],1)
        self.assertEqual(compare_runs([a,b],[a,b,b])['duplicates_resumed'],1)
        self.assertFalse(compare_runs([a],[dict(a,raw_text='changed')])['passed'])

    def test_suspicious_confirmed_sum_can_be_correct(self):
        a=dict(row(),price_type='exact',amount='10')
        m,_,_,_=evaluate([a],[a],'A')
        self.assertEqual(m[0]['exact_row_recall'],1)

import tempfile
import unittest
from pathlib import Path
from priceparcel.contract import GOLD, PREDICTION, check_contract
from priceparcel.evaluation import write_csv


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / 'data.csv'
        self.row = dict(site_id='test', split='train', url='https://example.org/',
                        section_name='Телефоны', row_order='1', service_name='Ремонт',
                        price_type='exact', amount='1000', amount_max='', currency='RUB',
                        unit='услуга', condition='', raw_text='Ремонт 1000 р.',
                        parser_version='v1')

    def write(self, row=None, fields=PREDICTION):
        write_csv(self.path, [row or self.row], fields)

    def test_utf8_without_bom_and_version(self):
        self.write()
        self.assertFalse(self.path.read_bytes().startswith(b'\xef\xbb\xbf'))
        self.assertEqual(len(check_contract(self.path, 'prediction')), 1)
        self.path.write_bytes(b'\xef\xbb\xbf' + self.path.read_bytes())
        with self.assertRaisesRegex(ValueError, 'BOM'):
            check_contract(self.path, 'prediction')

    def test_missing_version_and_wrong_schema_rejected(self):
        self.write(dict(self.row, parser_version=''))
        with self.assertRaisesRegex(ValueError, 'parser_version_required'):
            check_contract(self.path, 'prediction')
        self.write(fields=PREDICTION + ['extra'])
        with self.assertRaisesRegex(ValueError, 'колонки'):
            check_contract(self.path, 'prediction')

    def test_price_constraints(self):
        for changes in [dict(price_type='range', amount_max='500'),
                        dict(price_type='exact', amount_max='2000'),
                        dict(price_type='missing', amount='', currency='RUB'),
                        dict(price_type='cond_free', amount='0', condition='')]:
            self.write(dict(self.row, **changes))
            with self.assertRaises(ValueError):
                check_contract(self.path, 'prediction')
        self.write(dict(self.row, price_type='missing', amount='', currency=''))
        self.assertEqual(len(check_contract(self.path, 'prediction')), 1)

    def test_draft_gold_stays_unconfirmed(self):
        self.write(dict(self.row, labeled_by='u01_draft_unconfirmed', annotation_status='needs_human_review'), GOLD)
        rows = check_contract(self.path, 'gold')
        self.assertEqual(rows[0]['annotation_status'], 'needs_human_review')

    def test_strict_cli_rejects_version_mismatch_and_accepts_matching_version(self):
        import subprocess
        import sys
        self.write()
        gold = self.path.parent / 'gold.csv'
        write_csv(gold, [dict(self.row, labeled_by='u01_draft_unconfirmed', annotation_status='needs_human_review')], GOLD)
        command = [sys.executable, '-m', 'priceparcel', 'evaluate', '--strict-contract',
                   '--gold', str(gold), '--prediction', 'a=' + str(self.path),
                   '--out', str(self.path.parent / 'evaluation')]
        wrong = subprocess.run(command + ['--version', 'a=v2'], capture_output=True, text=True)
        self.assertNotEqual(wrong.returncode, 0)
        self.assertIn('parser_version CSV', wrong.stderr)
        correct = subprocess.run(command + ['--version', 'a=v1'], capture_output=True, text=True)
        self.assertEqual(correct.returncode, 0, correct.stderr)

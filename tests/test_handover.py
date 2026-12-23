import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from priceparcel.contract import GOLD, PREDICTION
from priceparcel.evaluation import write_csv
from priceparcel.handover import inspect_handover
from priceparcel.restart import compare_runs


class HandoverTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.sources = self.root / 'data/sources.csv'
        self.gold = self.root / 'gold.csv'
        self.dataset = self.root / 'dataset.json'
        self.prediction = self.root / 'prediction.csv'
        self.row = dict(site_id='site', split='train', url='https://example.org/0', section_name='Phones',
                        row_order='1', service_name='Repair', price_type='exact', amount='1000', amount_max='',
                        currency='RUB', unit='услуга', condition='', raw_text='Repair 1000',
                        labeled_by='u01_draft_unconfirmed', annotation_status='needs_human_review', parser_version='v1')
        self.registry = []
        for i in range(20):
            path = self.root / f'data/html/{i}.html'
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f'<html>Repair {i}</html>')
            self.registry.append(dict(site_id='site', split='train', url=f'https://example.org/{i}',
                section_name='Phones', archive_path=str(path.relative_to(self.root)), bytes=path.stat().st_size,
                sha256=hashlib.sha256(path.read_bytes()).hexdigest(), status='downloaded'))
        write_csv(self.sources, self.registry, list(self.registry[0]))
        write_csv(self.gold, [self.row], GOLD)
        write_csv(self.prediction, [self.row], PREDICTION)
        self.dataset.write_text(json.dumps({'sites':[dict(site_id='site', split='train', ownership_verified=False)]}))

    def inspect(self):
        return inspect_handover(self.gold, self.sources, self.dataset, {'a':self.prediction, 'b':self.prediction})

    def test_technical_pass_does_not_confirm_draft_or_approve_final_results(self):
        result = self.inspect()
        self.assertTrue(result['technical_ready'])
        self.assertEqual(result['gold']['unconfirmed_rows'], 1)
        self.assertIn('unconfirmed_gold_rows', result['final_blockers'])
        self.assertFalse(result['gold']['readiness']['ready'])

    def test_tampered_archive_and_split_detected(self):
        (self.root / 'data/html/0.html').write_text('tampered')
        self.registry[0]['split'] = 'holdout'
        write_csv(self.sources, self.registry, list(self.registry[0]))
        result = self.inspect()
        self.assertIn('archive_integrity', result['technical_issues'])
        self.assertIn('gold_archive_split_mismatch', result['technical_issues'])

    def test_schema_errors_do_not_hide_manifest_mismatch(self):
        write_csv(self.prediction, [self.row], PREDICTION + ['extra'])
        self.registry[0]['section_name'] = 'Other section'
        write_csv(self.sources, self.registry, list(self.registry[0]))
        result = self.inspect()
        self.assertIn('prediction_contract:a', result['technical_issues'])
        self.assertIn('section_manifest_not_aligned', result['technical_issues'])

    def test_empty_restart_is_not_success(self):
        result = compare_runs([], [])
        self.assertTrue(result['identical_content'])
        self.assertFalse(result['passed'])

    def test_old_database_schema_is_reported_for_multi_page_manifest(self):
        import sqlite3
        self.registry[0]['page_id'] = 'page0'
        fields = list(self.registry[0])
        write_csv(self.sources, self.registry, fields)
        connection = sqlite3.connect(self.root / 'data/archive_state.sqlite3')
        connection.execute('create table archive_state (site_id text primary key)')
        connection.commit()
        connection.close()
        result = self.inspect()
        self.assertIn('legacy_snapshot_db_missing_page_id_runtime_not_checked', result['warnings'])
        explicit = inspect_handover(self.gold, self.sources, self.dataset, {'a':self.prediction,'b':self.prediction}, state_db_path=self.root/'data/archive_state.sqlite3')
        self.assertIn('archive_state_schema_missing_page_id', explicit['technical_issues'])


    def test_explicit_multisection_manifest_preserves_a_second_section(self):
        import csv
        sections = [dict(self.registry[0]), dict(self.registry[0], section_name='Tablets')]
        manifest = self.root/'sections.csv'
        write_csv(manifest, sections, list(sections[0]))
        second = dict(self.row, section_name='Tablets')
        write_csv(self.gold, [self.row,second], GOLD)
        for row in sections: row['section_locator']='table'
        write_csv(manifest, sections, list(sections[0]))
        result=inspect_handover(self.gold,self.sources,self.dataset,{'a':self.prediction,'b':self.prediction},sections_path=manifest)
        self.assertEqual(result['gold']['section_mismatches'],[])
        self.assertNotIn('invalid_section_declaration',result['technical_issues'])
        sections[1]['sha256']='wrong'
        write_csv(manifest,sections,list(sections[0]))
        result=inspect_handover(self.gold,self.sources,self.dataset,{'a':self.prediction,'b':self.prediction},sections_path=manifest)
        self.assertIn('section_manifest_hash_mismatch',result['technical_issues'])

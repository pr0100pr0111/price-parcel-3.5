import csv
import hashlib
import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest
from priceparcel.contract import GOLD, PREDICTION
from priceparcel.evaluation import FIELDS, write_csv
from priceparcel.final_gate import final_gate
from priceparcel.quality import gold_readiness
from priceparcel.review import compare_reviews
from priceparcel.review_completion import check_review_completion, check_review_projection, row_key


class FinalGateTests(unittest.TestCase):
    """All confirmations below are temporary synthetic fixtures, not project labels."""
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root/'source.csv'
        self.gold = self.root/'gold.csv'
        self.dataset_path = self.root/'dataset.json'
        self.rows = []
        self.dataset = {'sites':[dict(site_id=f's{i}', split='train' if i < 8 else 'holdout',
                                 owner_group=f'owner{i}', ownership_verified=True) for i in range(12)]}
        self.dataset_path.write_text(json.dumps(self.dataset))
        for i in range(120):
            site = self.dataset['sites'][i % 12]
            self.rows.append(dict(site_id=site['site_id'], split=site['split'], url=f'https://example.org/{i%24}',
                section_name='Phones', row_order=str(i//24+1), service_name='Repair', price_type='exact',
                amount='1000', amount_max='', currency='RUB', unit='услуга', condition='',
                raw_text='Repair 1000', labeled_by='u01', annotation_status='confirmed'))
        write_csv(self.source, self.rows, GOLD)
        write_csv(self.gold, self.rows, GOLD)
        selected = random.Random(7).sample(self.rows, 30)
        self.selected = selected
        self.manifest = dict(seed=7, total=120, sample=30, gold_sha256=hashlib.sha256(self.source.read_bytes()).hexdigest(),
                             row_keys=[row_key(row) for row in selected])
        (self.root/'sample_manifest.json').write_text(json.dumps(self.manifest))
        for name, reviewer in [('review_coord.csv','u02'),('review_u05.csv','u03')]:
            forms = [dict(row_key=row_key(row), **{k:row[k] for k in ['site_id','url','section_name','row_order','raw_text']},
                          **{k:row[k] for k in FIELDS}, reviewer=reviewer, checked='true') for row in selected]
            write_csv(self.root/name, forms, list(forms[0]))

    def edit_form(self, name, field, value):
        path = self.root/name
        with path.open(encoding='utf-8', newline='') as f: rows=list(csv.DictReader(f))
        rows[0][field] = value
        write_csv(path, rows, list(rows[0]))

    def test_completed_review_and_final_gate(self):
        result=final_gate(self.gold, self.dataset_path, self.root, self.source)
        self.assertTrue(result['gold_readiness']['ready'])
        self.assertEqual(result['independent_review']['reviewed_rows'],30)

    def test_120_confirmed_rows_do_not_hide_an_extra_unconfirmed_row(self):
        extra=dict(self.rows[0], row_order='9', annotation_status='needs_human_review')
        result=gold_readiness(self.rows+[extra], self.dataset)
        self.assertEqual(result['confirmed_rows'],120)
        self.assertFalse(result['ready'])

    def test_string_false_and_shared_owners_are_not_verified_independence(self):
        self.dataset['sites'][0]['ownership_verified']='false'
        result=gold_readiness(self.rows,self.dataset)
        self.assertFalse(result['ready'])
        self.assertIn('s0',result['owner_checks_pending'])
        for site in self.dataset['sites']:
            site.update(ownership_verified=True, owner_group='shared')
        self.assertFalse(gold_readiness(self.rows,self.dataset)['ready'])

    def test_explicit_coordinator_acceptance_keeps_unknown_identity_visible(self):
        site = self.dataset['sites'][0]
        site.update(ownership_verified=False, owner_review_status='coordinator_accepted_uncertain')
        self.dataset['owner_assessment'] = {'decision':'accept_incomplete_evidence', 'reviewed_by':'u01',
                                            'statement':'Synthetic acceptance', 'accepted_sites':['s0']}
        result = gold_readiness(self.rows, self.dataset)
        self.assertTrue(result['ready'])
        self.assertEqual(result['owner_identity_unverified'], ['s0'])
        self.assertEqual(result['coordinator_accepted_unverified'], ['s0'])
        self.assertEqual(result['verified_owner_groups'], 11)
        self.dataset['owner_assessment']['statement'] = ''
        self.assertFalse(gold_readiness(self.rows, self.dataset)['ready'])
        self.dataset['owner_assessment']['statement'] = 'Synthetic acceptance'
        site['owner_review_status'] = 'pending'
        self.assertFalse(gold_readiness(self.rows, self.dataset)['ready'])

    def test_source_hash_and_sample_are_bound(self):
        self.source.write_bytes(self.source.read_bytes()+b'\n')
        with self.assertRaisesRegex(ValueError,'Хэш'):
            check_review_completion(self.root,self.source,self.gold)
        self.manifest['gold_sha256']=hashlib.sha256(self.source.read_bytes()).hexdigest()
        self.manifest['row_keys']=self.manifest['row_keys'][:1]
        (self.root/'sample_manifest.json').write_text(json.dumps(self.manifest))
        with self.assertRaises(ValueError):
            check_review_completion(self.root,self.source,self.gold)

    def test_case_variants_are_not_two_reviewers(self):
        path=self.root/'review_u05.csv'
        with path.open(encoding='utf-8',newline='') as f: rows=list(csv.DictReader(f))
        for row in rows: row['reviewer']='U02'
        write_csv(path,rows,list(rows[0]))
        with self.assertRaisesRegex(ValueError,'разных'):
            check_review_completion(self.root,self.source,self.gold)

    def test_unresolved_difference_then_recorded_correction(self):
        self.edit_form('review_u05.csv','amount','1500')
        compare_reviews(self.root)
        with self.assertRaisesRegex(ValueError,'причину'):
            check_review_completion(self.root,self.source,self.gold)
        p=self.root/'reconciliation_pending.csv'
        with p.open(encoding='utf-8',newline='') as f: decisions=list(csv.DictReader(f))
        decisions[0].update(final_value='1500', resolution_reason='Synthetic fixture decision')
        write_csv(p,decisions,list(decisions[0]))
        with self.assertRaisesRegex(ValueError,'не соответствует'):
            check_review_completion(self.root,self.source,self.gold)
        target=row_key(self.selected[0])
        final=[dict(row,amount='1500') if row_key(row)==target else row for row in self.rows]
        write_csv(self.gold,final,GOLD)
        self.assertTrue(check_review_completion(self.root,self.source,self.gold)['passed'])

    def test_projection_reports_only_retained_review_disagreements(self):
        self.edit_form('review_u05.csv', 'amount', '1500')
        compare_reviews(self.root)
        path = self.root / 'reconciliation_pending.csv'
        with path.open(encoding='utf-8', newline='') as stream:
            decisions = list(csv.DictReader(stream))
        decisions[0].update(final_value='1500', resolution_reason='Synthetic fixture decision')
        write_csv(path, decisions, list(decisions[0]))
        removed_key = row_key(self.selected[0])
        base = [dict(row, amount='1500') if row_key(row) == removed_key else row for row in self.rows]
        write_csv(self.gold, base, GOLD)
        sampled = set(self.manifest['row_keys'])
        removed_keys = {removed_key} | {row_key(row) for row in base if row_key(row) not in sampled}
        removed_keys = {removed_key} | set(sorted(removed_keys - {removed_key})[:3])
        subset, excluded = self.root / 'subset.csv', self.root / 'excluded.csv'
        write_csv(subset, [row for row in base if row_key(row) not in removed_keys], GOLD)
        write_csv(excluded, [row for row in base if row_key(row) in removed_keys], GOLD)
        proof = check_review_projection(self.root, self.source, self.gold, subset, excluded)
        self.assertEqual(proof['base_disagreements'], 1)
        self.assertEqual(proof['disagreements'], 0)
        self.assertEqual(proof['field_agreement'], 1.0)

    def test_unreviewed_content_changes_and_edited_source_text_rejected(self):
        sample=set(self.manifest['row_keys'])
        final=[dict(r) for r in self.rows]
        next(r for r in final if row_key(r) not in sample)['amount']='9000'
        write_csv(self.gold,final,GOLD)
        with self.assertRaisesRegex(ValueError,'не соответствует'):
            check_review_completion(self.root,self.source,self.gold)
        self.edit_form('review_coord.csv','raw_text','Changed source')
        with self.assertRaisesRegex(ValueError,'локаторы'):
            check_review_completion(self.root,self.source,self.gold)

    def test_final_cli_requires_and_records_evidence(self):
        prediction=self.root/'prediction.csv'
        write_csv(prediction,[dict(r,parser_version='fixture-v1') for r in self.rows],PREDICTION)
        source_rows=[]
        for i,row in enumerate(self.rows[:24]):
            path=self.root/f'data/html/{i}.html'
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text(f'<html>Repair {i}</html>')
            source_rows.append(dict(site_id=row['site_id'],split=row['split'],url=row['url'],section_name=row['section_name'],status='downloaded',archive_path=str(path.relative_to(self.root)),bytes=path.stat().st_size,sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
        sources=self.root/'data/sources.csv'
        write_csv(sources,source_rows,list(source_rows[0]))
        sections=self.root/'sections.csv'
        declared=[dict(r,section_locator='table') for r in source_rows]
        write_csv(sections,declared,list(declared[0]))
        out=self.root/'evaluation'
        command=[sys.executable,'-m','priceparcel','evaluate','--final','--gold',str(self.gold),
                 '--dataset',str(self.dataset_path),'--sources',str(sources),'--sections',str(sections),'--parser-sources',str(sections),'--review-folder',str(self.root),'--review-source-gold',str(self.source),
                 '--prediction','regex='+str(prediction),'--prediction','html='+str(prediction),
                 '--version','regex=fixture-v1','--version','html=fixture-v1','--out',str(out)]
        completed=subprocess.run(command,capture_output=True,text=True)
        self.assertEqual(completed.returncode,0,completed.stderr)
        manifest=json.loads((out/'evaluation_manifest.json').read_text())
        self.assertTrue(manifest['final_evaluation'])
        self.assertTrue(manifest['strict_contract'])
        self.assertEqual(manifest['final_evidence']['independent_review']['reviewed_rows'],30)
        from priceparcel.submission import verify_submission
        specification={'files':{'gold':'gold.csv','dataset':'dataset.json','sources':'data/sources.csv',
            'sections':'sections.csv','review_source':'source.csv','review_manifest':'sample_manifest.json',
            'prediction_a':'prediction.csv','prediction_b':'prediction.csv',
            'evaluation_manifest':'evaluation/evaluation_manifest.json'}}
        checked=verify_submission(self.root,specification)
        self.assertTrue(checked['automated_checks_passed'],checked['issues'])
        prediction.write_bytes(prediction.read_bytes()+b'\n')
        checked=verify_submission(self.root,specification)
        self.assertFalse(checked['automated_checks_passed'])
        self.assertIn('evaluation_prediction_changed:regex',checked['issues'])
        declared[0]['section_locator'] = 'another-table'
        changed_sources = self.root / 'changed_parser_sources.csv'
        write_csv(changed_sources, declared, list(declared[0]))
        command[command.index('--parser-sources') + 1] = str(changed_sources)
        command[command.index('--out') + 1] = str(self.root / 'rejected')
        rejected = subprocess.run(command, capture_output=True, text=True)
        self.assertNotEqual(rejected.returncode, 0)
        self.assertIn('Границы разделов', rejected.stderr)


    def test_twelve_sites_may_share_an_owner_within_the_same_split(self):
        self.dataset['sites'][1]['owner_group']=self.dataset['sites'][0]['owner_group']
        result=gold_readiness(self.rows,self.dataset)
        self.assertTrue(result['ready'])
        self.assertEqual(result['verified_owner_groups'],11)

    def test_same_url_under_different_site_ids_is_not_multiple_pages(self):
        rows=[dict(row,url='https://example.org/shared',row_order=str(i+1)) for i,row in enumerate(self.rows)]
        result=gold_readiness(rows,self.dataset)
        self.assertEqual(result['confirmed_pages'],1)
        self.assertFalse(result['ready'])

"""End-to-end projection verification with synthetic owner assertions only."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from priceparcel.submission import verify_submission

from priceparcel.store import ROOT, export, logical
DATA = export()


class SubmissionProjectionTests(unittest.TestCase):
    def test_complete_submission_binds_the_exclusion_file(self):
        spec = json.loads((ROOT / 'config/submission_category_447.json').read_text(encoding='utf-8'))
        dataset = json.loads((DATA / 'config/dataset.json').read_text(encoding='utf-8'))

        for site in dataset['sites']:
            site['ownership_verified'] = True
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            dataset_path = folder / 'synthetic-dataset.json'
            dataset_path.write_text(json.dumps(dataset), encoding='utf-8')
            evaluation = folder / 'evaluation'
            command = [sys.executable, '-m', 'priceparcel', 'evaluate', '--final',
                '--gold', str(DATA / 'reports/category_447/gold_447.csv'),
                '--dataset', str(dataset_path), '--sources', str(DATA / 'data/sources.csv'),
                '--sections', str(DATA / 'reports/category_447/sections_447.csv'),
                '--parser-sources', str(DATA / 'reports/category_447/evaluation_sources_447.csv'),
                '--review-folder', str(DATA / 'data/review-final-v1'),
                '--review-source-gold', str(DATA / 'data/review-source-v1.csv'),
                '--review-base-gold', str(DATA / 'data/gold_standard.csv'),
                '--review-exclusions', str(DATA / 'reports/category_447/excluded_navigator_offers.csv'),
                '--prediction', 'regex=' + str(DATA / 'reports/final-evaluation-v1/predictions_a.csv'),
                '--prediction', 'html=' + str(DATA / 'reports/final-evaluation-v1/predictions_b.csv'),
                '--version', 'regex=1.4.4', '--version', 'html=1.2.1', '--out', str(evaluation)]
            subprocess.run(command, cwd=ROOT, check=True, capture_output=True, text=True)
            subprocess.run([sys.executable, str(ROOT / 'scripts/attach_error_analysis.py'),
                            '--evaluation', str(evaluation), '--analyses',
                            str(DATA / 'reports/final-evaluation-v1/analyzed_errors.csv')],
                           cwd=ROOT, check=True, capture_output=True, text=True)
            package = folder / 'package'
            generated = {'evaluation_manifest', 'metrics_by_site', 'metrics_summary', 'errors_catalog'}
            for role, name in spec['files'].items():
                destination = package / name
                destination.parent.mkdir(parents=True, exist_ok=True)
                source = (dataset_path if role == 'dataset' else
                          evaluation / Path(name).name if role in generated else logical(ROOT / name, DATA))
                shutil.copyfile(source, destination)
            shutil.copytree(DATA / 'data/html', package / 'data/html')
            self.assertTrue(verify_submission(package, spec)['automated_checks_passed'])
            exclusions = package / spec['files']['review_exclusions']
            exclusions.write_bytes(exclusions.read_bytes() + b'\n')
            result = verify_submission(package, spec)
            self.assertIn('review_projection_changed_after_evaluation:exclusions_sha256', result['issues'])
            shutil.copyfile(DATA / spec['files']['review_exclusions'], exclusions)
            submitted_dataset = package / spec['files']['dataset']
            changed_dataset = json.loads(submitted_dataset.read_text())
            changed_dataset['note'] = 'Changed after evaluation'
            submitted_dataset.write_text(json.dumps(changed_dataset), encoding='utf-8')
            result = verify_submission(package, spec)
            self.assertIn('evaluation_input_changed:dataset', result['issues'])


if __name__ == '__main__':
    unittest.main()

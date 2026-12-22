import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from priceparcel.submission import verify_submission


class SubmissionTests(unittest.TestCase):
    def test_missing_files_do_not_pass(self):
        with tempfile.TemporaryDirectory() as folder:
            result=verify_submission(folder,{'files':{'gold':'data/gold.csv'}})
            self.assertFalse(result['automated_checks_passed'])
            self.assertIn('missing_or_empty:gold',result['issues'])

    def test_external_files_cannot_be_part_of_portable_submission(self):
        with tempfile.TemporaryDirectory() as folder:
            result=verify_submission(folder,{'files':{'gold':'../outside.csv'}})
            self.assertFalse(result['automated_checks_passed'])
            self.assertIn('outside_submission:gold',result['issues'])

    def test_cleanup_audit_does_not_delete_duplicate_evidence(self):
        import importlib.util
        spec=importlib.util.spec_from_file_location('cleanup_audit',Path(__file__).resolve().parents[1]/'scripts/audit_repository.py')
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            subprocess.run(['git','init','-q',str(root)],check=True)
            for name in ['baseline.csv','resumed.csv']:(root/name).write_text('same evidence\n')
            subprocess.run(['git','add','.'],cwd=root,check=True)
            result=module.audit(root)
            self.assertEqual(len(result['duplicate_groups']),1)
            self.assertTrue((root/'baseline.csv').exists())
            self.assertTrue((root/'resumed.csv').exists())

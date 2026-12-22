"""Synthetic integration fixtures only; no human confirmations in project data."""
import csv
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from priceparcel.contract import PREDICTION
from priceparcel.evaluation import write_csv
import test_final_gate as fixtures

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('dashboard_builder',ROOT/'tools/build_dashboard_inputs.py')
builder=importlib.util.module_from_spec(spec);spec.loader.exec_module(builder)


class U05IntegrationTests(unittest.TestCase):
    def test_review_directory_is_accepted_and_file_is_not(self):
        with tempfile.TemporaryDirectory() as temp:
            self.assertEqual(builder.need_directory(temp,'review'),Path(temp).resolve())
            path=Path(temp)/'file';path.write_text('x')
            with self.assertRaises(SystemExit):builder.need_directory(path,'review')

    def test_archive_manifest_preference_and_legacy_fallback(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);(root/'data').mkdir()
            legacy=root/'data/sources.csv';legacy.write_text('legacy')
            self.assertEqual(builder.archive_sources(root),legacy.resolve())
            proper=root/'data/evaluation_sources.csv';proper.write_text('proper')
            self.assertEqual(builder.archive_sources(root),proper.resolve())

    def test_final_builder_with_real_directory_and_no_sources_csv(self):
        fixture=fixtures.FinalGateTests('test_completed_review_and_final_gate');fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        folder=fixture.root
        prediction=folder/'prediction.csv'
        write_csv(prediction,[dict(r,parser_version='fixture-v1') for r in fixture.rows],PREDICTION)
        registry=[]
        for i,row in enumerate(fixture.rows[:24]):
            path=folder/f'data/html/{i}.html';path.parent.mkdir(parents=True,exist_ok=True);path.write_text(f'<html>{i}</html>')
            registry.append(dict(site_id=row['site_id'],split=row['split'],url=row['url'],section_name=row['section_name'],
                archive_path=str(path.relative_to(folder)),bytes=path.stat().st_size,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                status='downloaded',section_locator='table'))
        sources=folder/'data/evaluation_sources.csv';write_csv(sources,registry,list(registry[0]))
        benchmark=folder/'bench.csv';benchmark.write_text('method,volume_pages,seconds\nregex,24,1\nhtml,24,1\n')
        restart=folder/'restart.csv';restart.write_text('method,identical\nregex,True\nhtml,True\n')
        output=folder/'dashboard'
        command=[sys.executable,str(ROOT/'tools/build_dashboard_inputs.py'),'--final','--out',str(output),
            '--gold',str(fixture.gold),'--dataset',str(fixture.dataset_path),'--sections',str(sources),
            '--inputs-dir',str(folder),'--review-source',str(fixture.source),'--review-folder',str(folder),
            '--predictions-a',str(prediction),'--predictions-b',str(prediction),'--version-a','fixture-v1','--version-b','fixture-v1',
            '--benchmarks',str(benchmark),'--restart',str(restart),'--evaluator',str(ROOT)]
        result=subprocess.run(command,capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr+result.stdout)
        manifest=json.loads((output/'build_manifest.json').read_text())
        self.assertEqual(manifest['mode'],'FINAL')
        self.assertTrue(manifest['evaluation']['final_evaluation'])
        self.assertEqual(manifest['sources_sha256'],hashlib.sha256(sources.read_bytes()).hexdigest())
        self.assertFalse((output/'PROVISIONAL.txt').exists())

    def test_review_relative_paths_and_snapshot_binding(self):
        with tempfile.TemporaryDirectory(dir=ROOT.parent) as temp:
            path=Path(temp);gold=ROOT/'reports/coordinator_delivery/review_source_candidate_438.csv'
            snapshot=path/'nested/snapshot.csv';forms=path/'forms'
            command=[sys.executable,str(ROOT/'tools/review_25.py'),'prepare','--gold',str(gold.relative_to(ROOT)),
                '--snapshot',str(snapshot.relative_to(ROOT.parent)),'--out',str(forms.relative_to(ROOT.parent))]
            # Run from ROOT.parent: all user-provided relative paths resolve there.
            command[command.index('--gold')+1]=str(gold.relative_to(ROOT.parent))
            result=subprocess.run(command,cwd=ROOT.parent,capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            manifest=json.loads((forms/'sample_manifest.json').read_text());self.assertEqual(manifest['sample'],110)
            for name in ['review_coord.csv','review_u05.csv']:
                with (forms/name).open(encoding='utf-8') as f:rows=list(csv.DictReader(f))
                self.assertTrue(all(not r['checked'] and not r['reviewer'] for r in rows))
            manifest['gold_sha256']='stale';(forms/'sample_manifest.json').write_text(json.dumps(manifest))
            again=subprocess.run(command,cwd=ROOT.parent,capture_output=True,text=True)
            self.assertNotEqual(again.returncode,0)

"""Rebuild the pinned u02 packet with the coordinator queue. Never edits another branch."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from priceparcel.store import export
ORIGINAL_ZIP_SHA='e742cdf3e9f2475bde67cb732de0856f04bf9cb9d5138f958875b593e54c6f48'


def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def read(path):
    with Path(path).open(encoding='utf-8-sig',newline='') as stream:return list(csv.DictReader(stream))

def ordered_rows(rows,queue):
    key=lambda r:tuple(r[k] for k in ['site_id','split','url','section_name'])
    keys=[key(r) for r in rows];expected=[key(r) for r in queue]
    if len(set(keys))!=len(keys) or len(set(expected))!=len(expected) or set(keys)!=set(expected):
        raise ValueError('Different or duplicate section keys')
    if [int(r['rank']) for r in queue]!=list(range(1,len(queue)+1)):
        raise ValueError('Queue rank/order changed')
    index={key(r):r for r in rows}
    return [index[k] for k in expected]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source-zip',required=True,type=Path)
    p.add_argument('--out',required=True,type=Path)
    a=p.parse_args();out=a.out.resolve()
    if out.exists():p.error('Choose a new output directory')
    if digest(a.source_zip)!=ORIGINAL_ZIP_SHA:p.error('Source ZIP is not pinned u02 commit 677e39f')
    FIX=export()/'handover/u02_order_fix'
    queue=read(FIX/'coordinator_benchmark_queue.csv')
    inputs=json.loads((FIX/'coordinator_inputs.json').read_text())
    if digest(FIX/'coordinator_benchmark_queue.csv')!=inputs['files']['data/benchmark_queue.csv']:
        p.error('Coordinator queue hash changed')
    with zipfile.ZipFile(a.source_zip) as archive:
        for line in archive.read('SHA256SUMS').decode().splitlines():
            sha,name=line.split('  ',1)
            if hashlib.sha256(archive.read(name)).hexdigest()!=sha:raise ValueError(name)
        for name in archive.namelist():
            target=(out/name).resolve()
            if out not in target.parents:raise ValueError('Unsafe archive path')
        out.mkdir(parents=True)
        archive.extractall(out)
    original=read(out/'data/benchmark_sources.csv')
    expected=ordered_rows(original,queue)
    c=out/'coordinator';c.mkdir()
    shutil.copyfile(FIX/'coordinator_inputs.json',c/'inputs.json')
    shutil.copyfile(FIX/'coordinator_benchmark_queue.csv',c/'benchmark_queue.csv')
    audit=out/'audit.py';text=audit.read_text()
    needle='    benchmark = [r for r in selected if r["split"] in ("train", "holdout")]'
    assert text.count(needle)==1
    patch='''
    queue = read("coordinator/benchmark_queue.csv")
    section_key = lambda r: tuple(r[k] for k in ("site_id","split","url","section_name"))
    actual_keys = [section_key(r) for r in benchmark]
    expected_keys = [section_key(r) for r in queue]
    if (len(set(actual_keys)) != len(actual_keys) or len(set(expected_keys)) != len(expected_keys)
            or set(actual_keys) != set(expected_keys)
            or [int(r["rank"]) for r in queue] != list(range(1,len(queue)+1))):
        raise ValueError("Coordinator benchmark set/order mismatch")
    by_key = {section_key(r): r for r in benchmark}
    benchmark = [by_key[key] for key in expected_keys]
'''
    audit.write_text(text.replace(needle,needle+patch))
    lock_path=out/'inputs.lock.json';lock=json.loads(lock_path.read_text())
    lock['version']='FINAL-INPUTS-1 / coordinator-order-1'
    lock['coordinator_inputs_json']={'path':'coordinator/inputs.json','sha256':digest(c/'inputs.json')}
    for path in [c/'inputs.json',c/'benchmark_queue.csv']:lock['files'][str(path.relative_to(out))]=digest(path)
    lock_path.write_text(json.dumps(lock,ensure_ascii=False,indent=2)+'\n')
    pack=out/'pack.py';text=pack.read_text();needle='"freeze.sha256", "data/*.csv"'
    assert text.count(needle)==1
    pack.write_text(text.replace(needle,'"freeze.sha256", "data/*.csv", "coordinator/*"'))
    (out/'freeze.sha256').write_text(''.join(f'{digest(out/name)}  {name}\n' for name in ['audit.py','frozen_collector.py','inputs.lock.json','restart.py','owners.py','pack.py']))
    completed=subprocess.run([sys.executable,'audit.py'],cwd=out,capture_output=True,text=True)
    if completed.returncode:raise RuntimeError(completed.stderr+completed.stdout)
    if read(out/'data/benchmark_sources.csv')!=expected:raise ValueError('Audit did not reproduce exact reordered records')
    native_queue=read(out/'data/benchmark_queue.csv')
    if [r['page_id'] for r in native_queue]!=[r['page_id'] for r in queue]:raise ValueError('Queue page order mismatch')
    for name in ['gold_standard.csv','sections.csv','evaluation_sources.csv']:
        with zipfile.ZipFile(a.source_zip) as z:
            if (out/'data'/name).read_bytes()!=z.read('data/'+name):raise ValueError('Non-benchmark input changed: '+name)
    report=json.loads((out/'audit.json').read_text());assert not report['issues']
    summary={'source_commit':'677e39fb7f7d46c39ae72eb9e17666f0fc8d4110','source_zip_sha256':ORIGINAL_ZIP_SHA,
             'coordinator_inputs_sha256':digest(c/'inputs.json'),'queue_sha256':digest(c/'benchmark_queue.csv'),
             'sections':len(expected),'prefixes':report['prefixes'],'audit_issues':report['issues'],
             'non_benchmark_inputs_unchanged':True,'restart_reused':'Same HTML, set and collector; no new restart execution claimed.'}
    (out/'order_fix_verification.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
    with (out/'README.md').open('a') as f:f.write('\n\nCoordinator order correction: coordinator/benchmark_queue.csv is authoritative. Earlier statements about selected order and unknown coordinator lock are historical. See order_fix_verification.json. No changes to HTML, splits, gold or evaluation sections.\n')
    subprocess.run([sys.executable,'pack.py'],cwd=out,check=True)
    with zipfile.ZipFile(out/'u02_FINAL-INPUTS-1.zip') as archive:
        for line in archive.read('SHA256SUMS').decode().splitlines():
            sha,name=line.split('  ',1)
            assert hashlib.sha256(archive.read(name)).hexdigest()==sha,name
    print(json.dumps({'corrected_zip_sha256':digest(out/'u02_FINAL-INPUTS-1.zip'),'sections':len(expected),'audit_issues':0}))


if __name__=='__main__':main()

"""Reproduce accepted quality outputs and an explicitly provisional/final dashboard.

No merges, human approvals, owner decisions or PR changes are performed.
Use Python 3.12 on macOS/Linux. See README for the separate full benchmark command.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parent


def run(command,cwd,log,allowed=(0,)):
    with log.open('w',encoding='utf-8') as stream:
        result=subprocess.run(command,cwd=cwd,stdout=stream,stderr=subprocess.STDOUT)
    if result.returncode not in allowed:
        raise RuntimeError(f'Command failed ({result.returncode}); see {log}')
    return result.returncode


from priceparcel.handover import check_section_boundaries


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--workers',type=int,default=2)
    p.add_argument('--final',action='store_true')
    p.add_argument('--review-source',type=Path)
    p.add_argument('--review-folder',type=Path)
    p.add_argument('--review-base-gold',type=Path)
    p.add_argument('--review-exclusions',type=Path)
    p.add_argument('--benchmarks',type=Path)
    p.add_argument('--restart',type=Path)
    p.add_argument('--gold',type=Path,default=ROOT/'data/gold_standard.csv')
    p.add_argument('--sources',type=Path,default=ROOT/'data/evaluation_sources.csv')
    p.add_argument('--sections',type=Path,default=ROOT/'data/sections.csv')
    a=p.parse_args()
    from priceparcel.store import export, inputs
    workspace = export()
    inputs(a)
    if a.workers<1:p.error('workers must be positive')
    if sys.version_info<(3,10):p.error('Full pipeline requires Python 3.10+; benchmark environment is Python 3.12')
    output=a.out.expanduser().resolve()
    if output.exists():p.error('Choose a new --out; existing experiments are never overwritten')
    if a.final:
        if not all([a.review_source,a.review_folder,a.benchmarks,a.restart]):
            p.error('--final requires review-source, review-folder, benchmarks and restart')
        from priceparcel.final_gate import final_gate
        try:
            check_section_boundaries(a.sources, a.sections)
            final_gate(a.gold.resolve(),workspace/'config/dataset.json',a.review_folder,a.review_source,
                       a.review_base_gold,a.review_exclusions)
        except (ValueError, KeyError, OSError) as error:
            p.error(str(error))
    sources=a.sources.resolve()
    manifest_hash=hashlib.sha256(sources.read_bytes()).hexdigest()
    output.mkdir(parents=True)
    code_a=run([sys.executable,'-m','Parcel_A.run_final','--sources',str(sources),'--root',str(workspace),
        '--sources-sha256',manifest_hash,'--output-dir',str(output/'a')],ROOT,output/'a.log')
    code_b=run([sys.executable,'-m','parser_B.batch','--canonical',str(sources),'--archive-root',str(workspace),
        '--split','all','--workers',str(a.workers),'--state',str(output/'b.sqlite3'),
        '--output',str(output/'predictions_b.csv')],ROOT/'experiments/ab_benchmark',output/'b.log',allowed=(0,2))
    from priceparcel.contract import check_contract
    check_contract(output/'a/predictions_a.csv','prediction')
    check_contract(output/'predictions_b.csv','prediction')
    command=[sys.executable,str(ROOT/'tools/build_dashboard_inputs.py'),'--out',str(output/'dashboard'),
        '--predictions-a',str(output/'a/predictions_a.csv'),'--predictions-b',str(output/'predictions_b.csv'),
        '--version-a','1.4.4','--version-b','1.2.1','--evaluator',str(ROOT),
        '--gold',str(a.gold.resolve()),'--sections',str(a.sections.resolve()), '--parser-sources', str(sources),
        '--sources',str(workspace/'data/sources.csv'),'--dataset',str(workspace/'config/dataset.json'),
        '--note','A 1.4.4 / B 1.2.1; real attempts on all 28 sections; B exit 2 denotes explicit partial errors']
    if a.final:
        command.extend(['--final','--review-source',str(a.review_source.resolve()),'--review-folder',str(a.review_folder.resolve())])
        if a.review_base_gold and a.review_exclusions:
            command.extend(['--review-base-gold',str(a.review_base_gold.resolve()),
                            '--review-exclusions',str(a.review_exclusions.resolve())])
    for flag,value in [('benchmarks',a.benchmarks),('restart',a.restart)]:
        if value:command.extend(['--'+flag,str(value.resolve())])
    run(command,ROOT,output/'dashboard.log')
    (output/'pipeline.json').write_text(json.dumps({'mode':'FINAL' if a.final else 'PROVISIONAL',
        'A_exit_code':code_a,'B_exit_code':code_b,'sources_sha256':manifest_hash,
        'gold_sha256':hashlib.sha256(a.gold.resolve().read_bytes()).hexdigest(),
        'sections_sha256':hashlib.sha256(a.sections.resolve().read_bytes()).hexdigest(),
        'note':'Partial B errors are preserved, not repaired or hidden. Human independence is not asserted.'},indent=2)+'\n')
    print('Completed:',output)
    print('Dashboard:',sys.executable,ROOT/'run_app.py','--data-dir',output/'dashboard')


if __name__=='__main__':main()

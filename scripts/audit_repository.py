"""Inventory tracked files and conservative cleanup candidates. Never deletes files."""
import argparse
from collections import defaultdict, Counter
import csv
import hashlib
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import unquote


def audit(root):
    root = Path(root).resolve()
    tracked = subprocess.check_output(['git', 'ls-files', '-z'], cwd=root).decode().split('\0')
    tracked = [p for p in tracked if p]
    inventory, groups, links = [], defaultdict(list), []
    historical = ('reports/archive_restart/', 'reports/coordinator_preflight/', 'reports/coordinator_restart_current/',
                  'reports/coordinator_train_restart/', 'reports/parser_a_contract_probe', 'reports/pilot_gold_readiness',
                  'data/pilot/review/', 'data/pilot/review_standard/')
    old_inputs = {'data/pilot/gold_u01_draft.csv','data/pilot/gold_u01_review_ready.csv','data/pilot/gold_u01_reviewed.csv'}
    for name in tracked:
        path = root/name
        if not path.is_file():
            inventory.append(dict(path=name, bytes=0, sha256='', disposition='missing_tracked_file'))
            continue
        payload = path.read_bytes()
        digest = hashlib.sha256(payload).hexdigest()
        groups[digest].append(name)
        if name in old_inputs or name.startswith(historical):
            disposition = 'historical_candidate_keep_until_final'
        elif re.search(r'checkpoint_\d+\.json$',name):
            disposition = 'restart_evidence_not_runtime_cache'
        elif name.startswith('reports/'):
            disposition = 'experiment_evidence_review_before_packaging'
        else:
            disposition = 'keep_source_input_or_documentation'
        inventory.append(dict(path=name,bytes=len(payload),sha256=digest,disposition=disposition))
        if path.suffix=='.md':
            for target in re.findall(r'!?\[[^\]]*\]\(([^)]+)\)', payload.decode('utf-8')):
                target=target.strip().split(' "',1)[0].strip('<>')
                if not target or target.startswith(('#','http:','https:','mailto:','plugin:')):
                    continue
                target=unquote(target.split('#',1)[0])
                if target.startswith('/'):
                    links.append(dict(source=name,target=target,issue='absolute_host_path'))
                elif not (path.parent/target).exists():
                    links.append(dict(source=name,target=target,issue='missing_relative_target'))
    duplicates=[dict(sha256=k,bytes=(root/v[0]).stat().st_size,paths=v) for k,v in groups.items() if len(v)>1]
    return dict(tracked_files=len(tracked),total_bytes=sum(r['bytes'] for r in inventory),
                inventory=inventory,duplicate_groups=duplicates,link_issues=links,
                dispositions=dict(Counter(r['disposition'] for r in inventory)),
                policy='Candidates only. Restart checkpoints can be experiment evidence, not disposable caches. Nothing deleted.')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',default=Path(__file__).resolve().parents[1],type=Path)
    p.add_argument('--out',required=True,type=Path)
    a=p.parse_args()
    if a.out.exists():p.error('Choose a new output directory to preserve previous evidence')
    result=audit(a.root)
    a.out.mkdir(parents=True)
    with (a.out/'inventory.csv').open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=['path','bytes','sha256','disposition'],lineterminator='\n');w.writeheader();w.writerows(result.pop('inventory'))
    (a.out/'audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ['duplicate_groups','link_issues']},ensure_ascii=False))


if __name__=='__main__':main()

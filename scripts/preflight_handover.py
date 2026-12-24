"""Check delivered CSVs against the archive without merging branches or changing inputs."""
import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from priceparcel.handover import inspect_handover

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--gold', required=True)
p.add_argument('--sources', required=True)
p.add_argument('--dataset', required=True)
p.add_argument('--prediction', action='append', required=True, help='method=path.csv; twice')
p.add_argument('--out', required=True)
p.add_argument('--state-db', help='Actual runtime state; legacy archive DB is only a warning when not specified')
p.add_argument('--sections', help='Approved multi-section CSV with site_id,url,split,section_name,section_locator,sha256')
a = p.parse_args()
from priceparcel.store import inputs
inputs(a)
if Path(a.out).exists():
    p.error('Output exists; choose a new path to keep earlier evidence.')
methods = {}
for item in a.prediction:
    if '=' not in item:
        p.error('Prediction must be method=path.csv')
    method, path = item.split('=', 1)
    if not method or not path or method in methods:
        p.error('Methods must be nonempty and distinct')
    methods[method] = path
try:
    result = inspect_handover(a.gold, a.sources, a.dataset, methods, state_db_path=a.state_db, sections_path=a.sections)
except (OSError, ValueError, KeyError) as error:
    p.error(str(error))
target = Path(a.out)
target.parent.mkdir(parents=True, exist_ok=True)
target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(f"technical_ready={result['technical_ready']}; report={target}")
raise SystemExit(0 if result['technical_ready'] else 1)

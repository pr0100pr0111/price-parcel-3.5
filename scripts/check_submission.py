"""Check a completed, portable submission folder against explicit required files."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from priceparcel.submission import verify_submission

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--root',required=True,type=Path)
p.add_argument('--spec',default='config/submission_category_447.json',type=Path)
p.add_argument('--out',required=True,type=Path)
a=p.parse_args()
if a.out.exists():p.error('Choose a new report path')
from priceparcel.store import ROOT, LOCAL, export
import tempfile
import shutil

spec = json.loads(a.spec.read_text(encoding='utf-8'))
if a.root.resolve() == ROOT:
    LOCAL.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=LOCAL) as tmp:
        folder = export(Path(tmp))
        for name in ('README.md','requirements.txt','reports/final_report.md',
                     'dashboard/app.py','collector/collector.py'):
            (folder/name).parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(ROOT/name,folder/name)
        result = verify_submission(folder,spec)
else:
    result = verify_submission(a.root,spec)
a.out.parent.mkdir(parents=True,exist_ok=True)
a.out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(f"automated_checks_passed={result['automated_checks_passed']}; issues={len(result['issues'])}")
raise SystemExit(0 if result['automated_checks_passed'] else 1)

"""List disagreements between two strict prediction files; neither is a gold standard."""
import argparse
import json
from collections import Counter
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from priceparcel.contract import check_contract
from priceparcel.evaluation import FIELDS, match_rows, number, text, write_csv
from priceparcel.handover import sha

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--a',required=True)
p.add_argument('--b',required=True)
p.add_argument('--out',required=True)
a=p.parse_args()
out=Path(a.out)
if out.exists(): p.error('Choose a new output directory to keep previous evidence')
left,right=check_contract(a.a,'prediction'),check_contract(a.b,'prediction')
matches=match_rows(left,right)
rows=[]
for i,r in enumerate(left):
 other=right[matches[i]] if i in matches else None
 fields=[f for f in FIELDS if (number(r.get(f))!=number(other.get(f)) if f in {'amount','amount_max'} else text(r.get(f))!=text(other.get(f)))] if other else []
 if other is None or fields:
  rows.append(dict(site_id=r['site_id'],url=r['url'],section_name=r['section_name'],row_order=r['row_order'],
              kind='only_a' if other is None else 'field_difference',fields=','.join(fields),
              a_answer=json.dumps(r,ensure_ascii=False),b_answer=json.dumps(other,ensure_ascii=False) if other else '',
              review_decision='',reason=''))
for j,r in enumerate(right):
 if j not in set(matches.values()):
  rows.append(dict(site_id=r['site_id'],url=r['url'],section_name=r['section_name'],row_order=r['row_order'],
              kind='only_b',fields='',a_answer='',b_answer=json.dumps(r,ensure_ascii=False),review_decision='',reason=''))
out.mkdir(parents=True)
write_csv(out/'disagreements.csv',rows,['site_id','url','section_name','row_order','kind','fields','a_answer','b_answer','review_decision','reason'])
scopes=sorted({(r['site_id'],r['url'],r['section_name']) for r in left+right})
counts=[]
for site,url,section in scopes:
 counts.append(dict(site_id=site,url=url,section_name=section,
     rows_a=sum((r['site_id'],r['url'],r['section_name'])==(site,url,section) for r in left),
     rows_b=sum((r['site_id'],r['url'],r['section_name'])==(site,url,section) for r in right)))
write_csv(out/'section_counts.csv',counts,['site_id','url','section_name','rows_a','rows_b'])
manifest=dict(a_sha256=sha(a.a),b_sha256=sha(a.b),a_rows=len(left),b_rows=len(right),paired_rows=len(matches),
              disagreements=len(rows),kinds=dict(Counter(r['kind'] for r in rows)),
              note='Cross-method disagreements, not verified errors or quality metrics. Matching uses position and service name; prices do not select pairs. Decisions are blank.')
(out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(manifest,ensure_ascii=False))

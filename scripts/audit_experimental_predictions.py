"""Выделить нарушения CSV-контракта для ручной проверки, не меняя прогнозы."""
import collections,csv,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from priceparcel.evaluation import validate
D=ROOT/'reports/experimental-v15/archive'
def main():
 results={}
 for method in ('a','b'):
  with (D/f'predictions_{method}.csv').open(encoding='utf-8',newline='') as f:
   reader=csv.DictReader(f); rows=list(reader); fields=reader.fieldnames
  bad=[]
  for n,row in enumerate(rows,2):
   errors=[x for x in validate(row) if x!='suspicious_amount']
   if not all(row[k].strip() for k in ('site_id','section_name','raw_text')):errors.append('source_metadata_required')
   if errors:bad.append({'csv_line':n,'violations':';'.join(errors),**row})
  with (D/f'invalid_{method}.csv').open('w',encoding='utf-8',newline='') as f:
   w=csv.DictWriter(f,fieldnames=['csv_line','violations']+fields);w.writeheader();w.writerows(bad)
  results[method]={'rows':len(rows),'invalid_rows':len(bad),'violations':dict(collections.Counter(e for row in bad for e in row['violations'].split(';')))}
 (D/'contract_audit.json').write_text(json.dumps(results,ensure_ascii=False,indent=2)+'\n')
 print(json.dumps(results,ensure_ascii=False))
if __name__=='__main__':main()

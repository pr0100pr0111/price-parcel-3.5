"""Повтор 28 размеченных разделов: старый holdout является ретроспективным."""
import csv,hashlib,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from experiments.parser_a_v150.parcel import parse_html
from experiments.ab_benchmark.parser_B.parse_tables_next import parse_prices,FIELDS
D=ROOT/'reports/experimental-v15/gold_retest'
def main():
 D.mkdir(parents=True,exist_ok=True)
 with (ROOT/'reports/category_447/evaluation_sources_447.csv').open(encoding='utf-8',newline='') as f: sources=list(csv.DictReader(f))
 outputs={'a':[],'b':[]};errors=[]
 for s in sources:
  data=(ROOT/s['archive_path']).read_bytes()
  if hashlib.sha256(data).hexdigest()!=s['sha256']:raise ValueError('HTML hash mismatch '+s['url'])
  loc=json.loads(s['section_locator'])
  for method in ('a','b'):
   try:
    if method=='a': rows=[{k:r[k] for k in FIELDS} for r in parse_html(data,s['site_id'],s['split'],s['url'],s['section_name'],locator=loc)]
    else:rows=[dict(zip(FIELDS,r)) for r in parse_prices(data,s['url'],site_id=s['site_id'],split=s['split'],section_name=s['section_name'],locator=loc)]
    outputs[method].extend(rows)
   except (ValueError,TypeError,KeyError,IndexError) as e:errors.append({'method':method,'url':s['url'],'error':str(e)})
 for method,rows in outputs.items():
  with (D/f'predictions_{method}.csv').open('w',encoding='utf-8',newline='') as f:
   w=csv.DictWriter(f,fieldnames=FIELDS);w.writeheader();w.writerows(rows)
 (D/'page_errors.json').write_text(json.dumps(errors,ensure_ascii=False,indent=2)+'\n')
 print('Разделов:',len(sources),'строк:',{k:len(v) for k,v in outputs.items()},'ошибок:',len(errors))
if __name__=='__main__':main()

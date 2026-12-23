"""Повтор 320 архивных разделов новыми версиями; старый holdout уже изучался."""
import collections,csv,hashlib,io,json,sys,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from experiments.parser_a_v150.parcel import parse_html, CONTRACT
from experiments.ab_benchmark.parser_B.parse_tables_next import parse_prices, FIELDS
OUT=ROOT/'reports/experimental-v15/archive'
ARCHIVE=ROOT/'data/archive_320.zip'
def main():
 OUT.mkdir(parents=True,exist_ok=True)
 log=[]; outputs={'A':[],'B':[]}
 with zipfile.ZipFile(ARCHIVE) as z:
  sources=list(csv.DictReader(io.TextIOWrapper(z.open('data/benchmark_sources.csv'),encoding='utf-8-sig')))
  for n,s in enumerate(sources):
   data=z.read(s['archive_path']); assert hashlib.sha256(data).hexdigest()==s['sha256']
   loc=json.loads(s['section_locator']); args=(data,s['site_id'],s['split'],s['url'],s['section_name'])
   for method in ('A','B'):
    try:
     if method=='A': rows=[{k:r[k] for k in CONTRACT} for r in parse_html(*args,locator=loc)]
     else: rows=[dict(zip(FIELDS,r)) for r in parse_prices(data,s['url'],site_id=s['site_id'],split=s['split'],section_name=s['section_name'],locator=loc)]
     outputs[method].extend(rows); log.append({'position':n,'site_id':s['site_id'],'url':s['url'],'method':method,'status':'ok' if rows else 'empty','rows':len(rows),'error':''})
    except (ValueError,TypeError,KeyError,IndexError) as e: log.append({'position':n,'site_id':s['site_id'],'url':s['url'],'method':method,'status':'error','rows':0,'error':str(e)})
   if (n+1)%40==0:print(f'{n+1}/{len(sources)}',flush=True)
 for method,rows in outputs.items():
  with (OUT/f'predictions_{method.lower()}.csv').open('w',encoding='utf-8',newline='') as f:
   w=csv.DictWriter(f,fieldnames=FIELDS);w.writeheader();w.writerows(rows)
 with (OUT/'pages.csv').open('w',encoding='utf-8',newline='') as f:
  w=csv.DictWriter(f,fieldnames=['position','site_id','url','method','status','rows','error']);w.writeheader();w.writerows(log)
 summary={m:dict(collections.Counter(r['status'] for r in log if r['method']==m)) for m in outputs}
 summary['limitation']='Архив включает изученный ранее holdout. Это проверка работоспособности, а не независимая оценка качества.'
 (OUT/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n');print(json.dumps(summary,ensure_ascii=False))
if __name__=='__main__':main()

"""Build local read-only review sheets from archived source DOM and gold CSV."""
import argparse,csv,html,json,hashlib,copy
from pathlib import Path
from bs4 import BeautifulSoup
ROOT=Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0,str(ROOT))
from priceparcel.store import export, inputs, LOCAL
ROOT = export()
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--gold',type=Path,default=ROOT/'reports/coordinator_delivery/baseline_438.csv')
p.add_argument('--sources',type=Path,default=ROOT/'handover/u03_coordinator/evaluation_sources.csv')
p.add_argument('--out',type=Path,default=LOCAL/'source_review')
a=p.parse_args()
inputs(a)
OUT=a.out/'pages'
OUT.mkdir(parents=True,exist_ok=True)
sources=list(csv.DictReader(a.sources.open(encoding='utf-8')))
gold=list(csv.DictReader(a.gold.open(encoding='utf-8')))
fields=['row_order','service_name','price_type','amount','amount_max','currency','unit','condition']
manifest=[]
for i,s in enumerate(sources):
 p=ROOT/s['archive_path']; raw=p.read_bytes(); soup=BeautifulSoup(raw,'html.parser');loc=json.loads(s['section_locator']); root=soup.select(loc['root'])[loc.get('index',0)]; rows=root.select(loc['rows']); chosen=rows[loc.get('start',0):loc.get('end')]
 gs=[g for g in gold if g['url']==s['url'] and g['section_name']==s['section_name']]
 chunks=['<!doctype html><meta charset="utf-8"><style>body{font:16px sans-serif;max-width:1400px;margin:20px}table{border-collapse:collapse}td,th{border:1px solid #bbb;padding:5px}pre{white-space:pre-wrap}aside{background:#eee;padding:10px}</style>',f'<h1>Раздел {i}: {html.escape(s["site_id"])} — {html.escape(s["section_name"])}</h1>',f'<p>Источник: {html.escape(s["url"])}. HTML SHA256: {hashlib.sha256(raw).hexdigest()}</p>','<p>Проверка модели по источнику. Не является независимой человеческой проверкой.</p>','<h2>Исходные строки HTML</h2>']
 for n,row in enumerate(chosen,1):
  display=copy.deepcopy(row)
  for nested in display.select('tr'):nested.decompose()
  chunks.append(f'<p>Источник {n}: {html.escape(display.get_text(" | ",strip=True))}</p>')

 context=[e.get_text(' ',strip=True) for e in soup.select('h1,h2,h3,h4,p,small,td,.price-note,.ritm-price-note') if len(e.get_text(' ',strip=True))<1500 and any(t in e.get_text(' ',strip=True).lower() for t in ['запчаст','стоимост','деталь','диагност','*','без ремонта','в случае','при ремонт'])]
 chunks+=['<aside><h2>Контекст и сноски исходной страницы</h2>',html.escape('\n'.join(dict.fromkeys(context))),'</aside>','<h2>Эталон: все поля предложения</h2>','<table><tr>'+''.join('<th>'+f+'</th>' for f in fields)+'</tr>']
 for g in gs:chunks.append('<tr>'+''.join('<td>'+html.escape(g[f])+'</td>' for f in fields)+'</tr>')
 chunks+=['</table>',f'<p>Всего: {len(chosen)} исходных позиций, {len(gs)} предложений эталона.</p>']
 if i+1<len(sources):chunks.append(f'<a href="{i+1:02}.html">Следующий раздел</a>')
 (OUT/f'{i:02}.html').write_text('\n'.join(chunks),encoding='utf-8')
 manifest.append({'section_index':i,'site_id':s['site_id'],'url':s['url'],'section_name':s['section_name'],'html_sha256':hashlib.sha256(raw).hexdigest(),'source_positions':len(chosen),'gold_offers':len(gs),'sheet':f'pages/{i:02}.html'})
(a.out/'source_manifest.json').write_text(json.dumps({'gold_sha256':hashlib.sha256(a.gold.read_bytes()).hexdigest(),'sections':manifest},ensure_ascii=False,indent=2)+'\n')
print('Built',len(manifest),'read-only source review sheets')

"""Пилот на новой сохранённой странице; без заявления о ручном эталоне."""
import csv,hashlib,json,sys
from pathlib import Path
from bs4 import BeautifulSoup
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from Parcel_A.parcel import parse_html as a_old
from experiments.parser_a_v150.parcel import parse_html as a_new
from experiments.ab_benchmark.parser_B.parse_tables import parse_prices as b_old
from experiments.ab_benchmark.parser_B.parse_tables_next import parse_prices as b_new
from experiments.ab_benchmark.parser_B.parse_tables_next import FIELDS
D=ROOT/'reports/experimental-v15/new_sites'; html=(D/'iskra.html').read_bytes(); url='https://www.iskraservice.ru/remont-smartfonov/'
loc={'root':'table','index':0,'rows':'tr:not(.t)'}; section='Ремонт смартфонов'
def main():
 freeze=json.loads((ROOT/'reports/experimental-v15/freeze.json').read_text())
 for name,expected in freeze['sha256'].items():
  if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=expected: raise ValueError('Код отличается от зафиксированной версии: '+name)
 soup=BeautifulSoup(html,'html.parser'); table=soup.select('table')[0]
 source=[]
 for tr in table.select('tr'):
  cells=tr.find_all(['td','th'],recursive=False)
  if len(cells)>=2:source.append({'row_type':'heading' if tr.select_one('th') or 't' in tr.get('class',[]) else 'offer','source_text':' | '.join(c.get_text(' ',strip=True) for c in cells),'needs_human_review':'yes'})
 with (D/'iskra_source_review.csv').open('w',encoding='utf-8',newline='') as f:
  w=csv.DictWriter(f,fieldnames=['row_type','source_text','needs_human_review']);w.writeheader();w.writerows(source)
 for name,parser in [('a_old',a_old),('a_new',a_new),('b_old',b_old),('b_new',b_new)]:
  if name.startswith('a'): rows=parser(html,'iskra','holdout',url,section,locator=loc);rows=[{k:r[k] for k in FIELDS} for r in rows]
  else:rows=[dict(zip(FIELDS,r)) for r in parser(html,url,site_id='iskra',split='holdout',section_name=section,locator=loc)]
  with (D/f'iskra_{name}.csv').open('w',encoding='utf-8',newline='') as f:
   w=csv.DictWriter(f,fieldnames=FIELDS);w.writeheader();w.writerows(rows)
  print(name,len(rows))
 print('source rows:',len(source),'offers:',sum(r['row_type']=='offer' for r in source))
if __name__=='__main__':main()

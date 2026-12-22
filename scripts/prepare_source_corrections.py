import csv,json,hashlib,copy
from pathlib import Path
R=Path(__file__).resolve().parents[1];O=R/'reports/source_review';O.mkdir(exist_ok=True)
if hashlib.sha256((R/'reports/coordinator_delivery/baseline_438.csv').read_bytes()).hexdigest()!='63d7fdef95d488d74c6288021a158353c3e0e66d179f30522e31c9a0577aa422':
 raise ValueError('These source-review decisions apply only to the frozen 438-row input')
def read(p):return list(csv.DictReader(p.open(encoding='utf-8')))
def write(p,rows,fields=None):
 with p.open('w',encoding='utf-8',newline='') as f:
  w=csv.DictWriter(f,fieldnames=fields or list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
gold=read(R/'reports/coordinator_delivery/baseline_438.csv'); candidate=copy.deepcopy(gold);changes=[];additions=[]
komp='Цены — за работу. Деталь оплачивается отдельно, её стоимость согласуем до начала ремонта.'
ritm='Цены за работы без стоимости запчастей. Итоговая сумма - после диагностики и согласования. Без НДС (УСН). Прайс актуален с 01.06.2026.'
usb='Стоимость ремонта указана без учета запчастей. Итоговая стоимость будет зависеть от цены на запчасть'
repair='Цены за работу. Запчасть рассчитывается отдельно.'
def append(r,text):r['condition']='; '.join(x for x in [r['condition'],text] if x)
for n,r in enumerate(candidate):
 old=gold[n];reasons=[]
 if r['site_id']=='kompyuternaya_spb':r['condition']='; '.join(x for x in [komp,r['condition']] if x);reasons.append('Немаркированная общая сноска price-note относится ко всему разделу.')
 if r['site_id']=='ritmservice':
  r['condition']='; '.join(x for x in [ritm,r['condition']] if x);reasons.append('Пропущена общая сноска ritm-price-note.')
  if r['row_order']=='1' and r['amount']=='2000':r['service_name']='Диагностика (без ремонта)'
 if r['site_id']=='usbshop44':
  append(r,usb);reasons.append('Общая немаркированная сноска о запчастях пропущена.')
  name=r['service_name']
  if '(цена зависит от модели телефона)' in name:r['service_name']=name.replace(' (цена зависит от модели телефона)','');append(r,'цена зависит от модели телефона')
  if name.startswith('Восстановление после попадания жидкости ('):
   r['service_name']='Восстановление после попадания жидкости';append(r,name[len(r['service_name']):].strip(' ()'))
  if '(Не все модели телефонов, уточняйте у менеджера)' in name:r['service_name']=r['service_name'].replace(' (Не все модели телефонов, уточняйте у менеджера)','');append(r,'Не все модели телефонов, уточняйте у менеджера')
 if r['site_id']=='repairmobile':
  append(r,repair);reasons.append('Общая сноска о работе без запчастей пропущена; явное условие отделено от названия.')
  splits=[', если ', ' при подтверждённом ', ' по итогам осмотра',' по результатам диагностики']
  for cut in splits:
   if cut in r['service_name']:
    before,after=r['service_name'].split(cut,1);r['service_name']=before;append(r,cut.strip(', ')+' '+after if after else cut.strip());break
 if r['site_id']=='tvoy_servis' and r['row_order']=='23':
  r['service_name']='Восстановление данных';append(r,'при технической возможности');reasons.append('Условие возможности выполнения перенесено в condition.')
 if r['site_id']=='dilaxy' and r['row_order']=='13':
  r['condition']='По запросу; Работа с вашей запчастью';reasons.append('Для missing сохранена фраза цены «По запросу».')
 if r['site_id']=='helpservis':
  reasons.append('Раздел требует повторной проверки из-за обрезанных границ, ценовых альтернатив и подзаголовков.')
  order=int(r['row_order'])
  if order in [1,4,7,9,10,11]:r['condition']=''
  if order in [20,21]:append(r,'Разборка ч/з модуль (Samsung Galaxy и др.)')
  if order>=27:append(r,'Ремонт навигатора')
  if order in [15,16]:append(r,'без запчастей')
  if order==30:append(r,'без учета стоимости деталей')
  if order==32:append(r,'без стоимости лицензионной программы')
 if reasons:
  r['labeled_by']='source_review_draft';r['annotation_status']='needs_human_review'
  changes.append({'source_csv_line':n+2,'site_id':r['site_id'],'url':r['url'],'section_name':r['section_name'],'row_order':r['row_order'],'before':json.dumps(old,ensure_ascii=False),'after':json.dumps(r,ensure_ascii=False),'reason':' '.join(reasons)})
# Explicit alternatives read from the notes column. Preserve literal group names, do not infer missing model boundaries.
alts={1:[('Диагностика телефонов/планшетов (залитых жидкостью телефонов)','exact','200','','залитых жидкостью телефонов')],4:[('Замена дисплейного модуля Apple ('+label+')','exact',amount,'',label) for label,amount in [('Свыше 8-ки','1500'),('8plus','2000'),('iphone 10','2500'),('XS','2500'),('XR','2500'),('XS MAX','3500'),('iphone 11','3000'),('Iphone 11 pro/11 pro max','4000'),('iphone 12/12 mini/12 pro','4000'),('iphone 12 pro max','4500')]],7:[('Замена аккумулятора Apple (Свыше 8-ки)','range','1200','3000','Свыше 8-ки')],9:[('Замена динамика/микрофона Apple','exact','1200','','Apple')],10:[('Замена р/п Apple','exact','1200','','Apple'),('Замена р/наушники Apple','exact','1200','','Apple')],11:[('Замена шлейфов кнопки включения Apple (Свыше 8-ки)','exact','1200','','Свыше 8-ки')]}
expanded=[]
for r in candidate:
 expanded.append(r)
 if r['site_id']=='helpservis':
  for name,kind,amount,amax,condition in alts.get(int(r['row_order']),[]):
   a=dict(r,service_name=name,price_type=kind,amount=amount,amount_max=amax,condition=condition,labeled_by='source_review_draft',annotation_status='needs_human_review');expanded.append(a);additions.append(a)
write(O/'gold_candidate_v2.csv',expanded);write(O/'changes.csv',changes);write(O/'added_offers.csv',additions)
ss=read(R/'handover/u03_coordinator/evaluation_sources.csv')
for s in ss:
 if s['site_id']=='helpservis':
  loc=json.loads(s['section_locator']);loc['end']=None;s['section_locator']=json.dumps(loc,ensure_ascii=False);s['rows']='33';s['last']='Восстановление контактов на материнской плате От 1000 От сложности';s['stage']='source-review-v2'
write(O/'evaluation_sources_v2.csv',ss)
sections=read(R/'data/sections.csv')
for s in sections:
 if s['site_id']=='helpservis':loc=json.loads(s['section_locator']);loc['end']=None;s['section_locator']=json.dumps(loc,ensure_ascii=False)
write(O/'sections_v2.csv',sections)
manifest=json.loads((O/'source_manifest.json').read_text());manifest.update({'kind':'model_source_review_not_human_independent_review','original_rows_inspected':len(gold),'candidate_rows':len(expanded),'rows_reopened':len(changes),'added_offers':len(additions),'candidate_sha256':hashlib.sha256((O/'gold_candidate_v2.csv').read_bytes()).hexdigest(),'human_review_forms_modified':False,'original_gold_modified':False,'benchmark_inputs_modified':False,'limitations':['Review sheets display selected DOM text; CSS/JS execution of original remote sites is not evaluated.','Original money values matched visible source; source scope and conditions have findings.','Apple note applicability remains for human confirmation; no unstated default model range inferred.','Six navigator offers and diagnostic context require confirmation of category scope before final acceptance.']})
for s in manifest['sections']:s['review_status']='source_compared_with_findings' if s['site_id'] in ['tvoy_servis','kompyuternaya_spb','ritmservice','usbshop44','repairmobile','helpservis','dilaxy'] else 'source_compared_no_material_difference_observed'
(O/'review_receipt.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
print({k:manifest[k] for k in ['original_rows_inspected','candidate_rows','rows_reopened','added_offers']})

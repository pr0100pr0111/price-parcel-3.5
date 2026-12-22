"""Attach source/code-backed explanations to selected provisional error instances."""
import csv,json
from pathlib import Path
R=Path(__file__).resolve().parents[1];O=R/'reports/source_review';P=O/'evaluation_v2/errors_catalog.csv'
rows=list(csv.DictReader(P.open(encoding='utf-8')))
# Case IDs belong to this exact candidate evaluation, not the historical 438-row run.
explanations={
'regex-0001':('A: div содержит цену 900 без денежного суффикса; строка блока не получает табличный контекст валюты. Результат missing вместо exact.','Цена теряется; не импортировать как предложение без стоимости.','Parcel_A/parcel.py:text_prices, block parsing'),
'html-0001':('B: для site_id asc нет BLOCK_FIELDS; в логе page_error ValueError. Это ошибка всего раздела, не отсутствие цены в источнике.','Полностью потеряны 25 услуг; общий recall обязан учитывать их.','parser_B/parse_tables.py:block_fields; parser_b_attempts.jsonl'),
'regex-0028':('A не распознаёт заголовок с первой ячейкой № как заголовок услуги. Столбцы сдвинуты, цена 500 остаётся в имени, тип missing.','Некорректны имя и сумма; такой CSV формально валиден, но непригоден к импорту.','Parcel_A/html_reader.py:HEADER_NAME; Parcel_A/parcel.py:parse_table_row'),
'regex-0029':('Та же ошибка колонок A на строке диапазона: 800–1200 не попадает в amount/amount_max. Это отдельный пример, не новый класс причины.','Пропадают обе границы, условия смешиваются с названием.','Parcel_A/parcel.py:parse_table_row'),
'regex-0033':('В примечании Helpservis явно указан iphone 10 — 2500; отдельного предложения A не выдаёт. Новый эталонный вариант ещё не утверждён человеком.','Неполнота предложений для конкретной модели; не приписывать базовую цену всем iPhone.','Helpservis: строка 4, колонка примечания; raw_text'),
'regex-0072':('После исправления границ строка 31 уже поступает A, но цена 500 по-прежнему уходит в имя из-за неверной схемы колонок. Старый пропуск до исправления был также вызван end=34.','Один пропуск источника устранён; извлечение цены остаётся неверным.','evaluation_sources_v2.csv; Parcel_A/html_reader.py; raw prediction'),
'html-0026':('У B заголовок из td с первой ячейкой № не распознан: table_columns выбирает цену по индексу 1, где находится название. Числовая цена не обнаружена.','Пустой раздел из 49 кандидатных предложений, не успешный разбор.','parser_B/parse_tables.py:table_columns, table_fields'),
'html-0097':('В названии диагностики сказано «в случае ремонта бесплатно», цена от 500 — платная альтернатива. B выдаёт только from 500, не разделяет условную бесплатность. Сопоставление выбрало бесплатный эталон по имени.','Нельзя считать диагностику всегда платной или всегда бесплатной.','Printservis: строка 1; parser_B/parse_tables.py:variants, normalize_cell'),
'html-0098':('Вторая запись той же условной диагностики не создана B. Этот пропуск связан с html-0097; две записи каталога не означают два независимых дефекта.','Теряется предложение платной диагностики без ремонта.','Printservis: строка 1; raw prediction'),
'html-0099':('Локатор уже выбирает a.item, но BLOCK_FIELDS rabit ищет вложенный a и p. Внутри a.item лежат span и span.price, поэтому name_node отсутствует и строка молча пропускается.','24 услуги потеряны без page_error; нужно учитывать empty, а не только exceptions.','parser_B/parse_tables.py:BLOCK_FIELDS, block_fields'),
'html-0123':('В таблице Repairmobile денежный столбец называется «Работа». B распознаёт только Цена/Стоимость и выбирает индекс 1 (Что проверяем), где суммы нет. Имя также фиксировано в cells[0], а услуга находится в третьем столбце.','Весь раздел пуст; нужны разные колонки симптома, услуги и цены.','parser_B/parse_tables.py:PRICE_HEADER, table_columns, table_fields'),
'html-0131':('B не разделяет диагностику 2000 и бесплатно при ремонте. У платной строки оставлено условие бесплатного варианта, общая сноска потеряна.','Противоречивое предложение: клиенту неверно сообщается условие применения 2000.','Ritmservice: строка 1; raw prediction'),
'html-0132':('Условно бесплатная диагностика Ritmservice не создана отдельной строкой. Связано с html-0131, не отдельный алгоритмический класс.','Неполная выдача бесплатного при ремонте варианта.','Ritmservice: строка 1'),
'html-0133':('Общая немаркированная сноска ritm-price-note не попадает в NOTE_SELECTOR B. Сумма верна, но запчасти, согласование, НДС и дата прайса не сохранены.','Цена за работу может быть принята за полную стоимость.','parser_B/parse_tables.py:NOTE_SELECTOR; source notes page'),
'html-0075':('B не переносит общую price-note. Условие «при ремонте» сохранено, но отсутствует уточнение про отдельно оплачиваемую деталь.','Нельзя сравнивать цену работы с полной ценой ремонта без оговорки.','Kompyuternaya SPb: price-note; parser_B/parse_tables.py:NOTE_SELECTOR'),
'regex-0098':('A сохраняет «цена зависит от модели телефона» в имени, не в condition, и пропускает общую сноску в td за пределами выбранной таблицы.','Неполная стоимость и шум в имени; семантика цены требует проверки.','USBShop: телефонная строка 2 и общая сноска'),
'html-0147':('B также оставляет условие модели внутри имени и не подхватывает общую сноску из отдельного td.','То же ограничение импорта независимо для метода B.','parser_B/parse_tables.py:table_fields, NOTE_SELECTOR'),
'regex-0084':('A не отделяет явное условие «при подтверждённом повреждении» от названия и не сохраняет общее исключение стоимости детали.','Услуга и применимость смешаны; полная цена не известна.','Repairmobile: строка 2 и nokia-desk__note'),
}
selected=[]
for r in rows:
 if r['error_id'] in explanations:
  why,impact,evidence=explanations[r['error_id']];r=dict(r);r.update(root_cause=why,import_impact=impact,review_status='source_analysis_provisional',evidence=evidence);selected.append(r)
assert len(selected)==len(explanations),(len(selected),len(explanations))
with (O/'analyzed_errors.csv').open('w',encoding='utf-8',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(selected[0]),lineterminator='\n');w.writeheader();w.writerows(selected)
(O/'error_analysis.md').write_text('# Разбор 18 записей ошибок\n\nНабор: кандидат 454, A 1.4.3 / B 1.2.0. Это анализ по HTML и коду, а не независимая человеческая сверка. Данные не использованы для изменения правил парсеров. Связанные missing/extra и две альтернативы одной диагностики не считаются разными корневыми причинами. Изменения названий могут влиять на нечёткое сопоставление; все 291 записи каталога нельзя считать 291 уникальным дефектом.\n\n'+ '\n\n'.join('## '+r['error_id']+' — '+r['site_id']+', строка '+r['row_order']+'\n\n'+r['root_cause']+'\n\nПоследствие: '+r['import_impact']+'\n\nДоказательство: '+r['evidence'] for r in selected)+'\n')
print('Analyzed',len(selected),'provisional error instances')

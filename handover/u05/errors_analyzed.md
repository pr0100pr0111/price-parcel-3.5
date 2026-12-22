# Разобранные ошибки (PROVISIONAL, train)

17 ошибок из прогона pinned snapshots: A 1.4.2 (a8bf35d), B 1.2.0 (81e9e13), оценщик u01 4bf2fe3.
Это train-разделы текущего эталона; holdout не запускался. После финальных выгрузок ошибки нужно перепроверить.

| ID | Метод | Сайт | Строка | Тип | Причина |
|---|---|---|---|---|---|
| u05-01 | html | rabit | 1 | missed_row | Метод B не извлёк строку из этого блока. На разделе rabit B вернул 0 строк (карточки .categories__list > a.item); на rep |
| u05-02 | html | rabit | 2 | missed_row | Метод B не извлёк строку из этого блока. На разделе rabit B вернул 0 строк (карточки .categories__list > a.item); на rep |
| u05-03 | html | rabit | 3 | missed_row | Метод B не извлёк строку из этого блока. На разделе rabit B вернул 0 строк (карточки .categories__list > a.item); на rep |
| u05-04 | html | rabit | 4 | missed_row | Метод B не извлёк строку из этого блока. На разделе rabit B вернул 0 строк (карточки .categories__list > a.item); на rep |
| u05-05 | html | repairmobile | 1 | missed_row | Метод B не извлёк строку из этого блока. На разделе rabit B вернул 0 строк (карточки .categories__list > a.item); на rep |
| u05-06 | html | repairmobile | 3 | missed_row | Метод B не извлёк строку из этого блока. На разделе rabit B вернул 0 строк (карточки .categories__list > a.item); на rep |
| u05-07 | html | repairmobile | 7 | missed_row | Метод B не извлёк строку из этого блока. На разделе rabit B вернул 0 строк (карточки .categories__list > a.item); на rep |
| u05-08 | html | printservis | 1 | missed_row | Метод B не извлёк строку из этого блока. На разделе rabit B вернул 0 строк (карточки .categories__list > a.item); на rep |
| u05-09 | html | printservis | 1 | service_name,price_type,amount,condition | Метод B не разложил "Диагностика (в случае ремонта бесплатно) / от 500 руб." на два предложения по стандарту (без ремонт |
| u05-10 | html | dilaxy | 13 | condition | Метод B исказил condition: в dilaxy добавил маркер отсутствующей цены "По запросу" к "Работа с вашей запчастью"; в ritms |
| u05-11 | html | ritmservice | 1 | missed_row | Метод B не извлёк строку из этого блока. На разделе rabit B вернул 0 строк (карточки .categories__list > a.item); на rep |
| u05-12 | html | ritmservice | 1 | condition | Метод B исказил condition: в dilaxy добавил маркер отсутствующей цены "По запросу" к "Работа с вашей запчастью"; в ritms |
| u05-13 | regex | dilaxy | 6 | condition | Метод A верно взял название и цену из карточки dilaxy, но не перенёс пояснение под ценой (.dcat-labor-label) в condition |
| u05-14 | regex | dilaxy | 12 | condition | Метод A верно взял название и цену из карточки dilaxy, но не перенёс пояснение под ценой (.dcat-labor-label) в condition |
| u05-15 | regex | dilaxy | 14 | condition | Метод A верно взял название и цену из карточки dilaxy, но не перенёс пояснение под ценой (.dcat-labor-label) в condition |
| u05-16 | regex | repairmobile | 2 | service_name | Метод A склеил первые три колонки таблицы ("Что вы замечаете", "Что проверяем", "Возможная работа") в service_name; в эт |
| u05-17 | regex | repairmobile | 5 | service_name | Метод A склеил первые три колонки таблицы ("Что вы замечаете", "Что проверяем", "Возможная работа") в service_name; в эт |

Полные ответы, raw_text, файл и SHA-256 источника — в errors_analyzed.csv.
Каждая запись проверяема: source_file/source_sha256 указывают HTML, gold_answer и method_answer — JSON ответов.

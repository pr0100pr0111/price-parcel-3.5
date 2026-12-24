# Источники и отбор страниц

Для исследования цен на ремонт смартфонов и планшетов рассмотрели 22 страницы. На сайтах со смешанным прайс-листом отбирали разделы по теме исследования. В столбце «Категория» указано содержание страницы целиком. Число таблиц и наличие JSON-LD определены по сохранённому HTML.

## Журнал отбора

[Скачать журнал в CSV](templates/sources_template.csv). Столбец «Выборка» показывает итоговое распределение из `data/sources.csv`. HTTP 200 означает успешную загрузку страницы и сам по себе не подтверждает разрешение на автоматический сбор.

| site_id | Страница | Таблиц на странице | JSON-LD | Категория | Выборка | Заметки |
| --- | --- | --- | --- | --- | --- | --- |
| aiti_nn | [www.aiti-nn.ru](https://www.aiti-nn.ru/price.html) | 12 | нет | смешанная | train | много таблиц |
| asc | [kzn.asc-rem.ru](https://kzn.asc-rem.ru/remont-planshetov) | 0 | да | планшеты | holdout | таблиц нет; есть JSON-LD |
| askon55 | [askon55.ru](https://askon55.ru/price/) | 5 | да | смешанная | train | есть JSON-LD; много таблиц |
| astraservice | [astraservice.ru](https://astraservice.ru/remont-planshetov/) | 0 | да | планшеты | train | таблиц нет; есть JSON-LD |
| click_s | [click-s.ru](https://click-s.ru/) | 7 | нет | смешанная | train | много таблиц |
| dilaxy | [www.dilaxy.ru](https://www.dilaxy.ru/remont-telefonov/remont-apple-iphone/iphone-13.html) | 1 | нет | телефоны | train |  |
| gostsc | [gostsc.ru](https://gostsc.ru/tablet/price-repair-tablet.html) | 5 | нет | планшеты | holdout | много таблиц |
| helpservis | [helpservis.ru](https://helpservis.ru/prajs-list-na-remont-telefonov-planshetov-i-navigatorov) | 1 | нет | смешанная | holdout |  |
| kompyuternaya_spb | [kompyuternaya.spb.ru](https://kompyuternaya.spb.ru/uslugi/remont-planshetov) | 1 | да | планшеты | train | есть JSON-LD |
| kompyuternaya_spb | [kompyuternaya.spb.ru](https://kompyuternaya.spb.ru/uslugi/remont-telefonov) | 2 | да | телефоны | train | есть JSON-LD |
| pedant | [pedant-novosibirsk.ru · iPhone 12](https://pedant-novosibirsk.ru/remont-iphone-12-12mini-12pro-12promax/) | 1 | да | телефоны | holdout | есть JSON-LD |
| pedant | [pedant-novosibirsk.ru · iPhone 13](https://pedant-novosibirsk.ru/remont-iphone-13-13mini-13pro-13promax/) | 1 | да | телефоны | holdout | есть JSON-LD |
| pedant | [pedant-novosibirsk.ru · iPhone 14](https://pedant-novosibirsk.ru/remont-iphone-14-14plus-14pro-14promax/) | 1 | да | телефоны | holdout | есть JSON-LD |
| printservis | [www.printservis.ru](https://www.printservis.ru/id/remont_telefonov_planshety/) | 3 | нет | телефоны и планшеты | train |  |
| quantumservice | [quantumservice.ru](https://quantumservice.ru/pricelist) | 0 | да | смешанная | вне выборки | таблиц нет; есть JSON-LD |
| rabit | [rabit.ru](https://rabit.ru/tablet/) | 1 | да | планшеты | train | есть JSON-LD |
| remont_telefonov_spb | [remont-telefonov-spb.ru](https://remont-telefonov-spb.ru/prices/) | 5 | нет | телефоны | train | много таблиц |
| repairmobile | [repairmobile.ru](https://repairmobile.ru/phones/) | 1 | да | телефоны | train | есть JSON-LD |
| ritmservice | [www.ritmservice.ru](https://www.ritmservice.ru/direction/telefon-remont/) | 1 | да | смешанная | train | есть JSON-LD |
| tvoy_servis | [tvoy-servis.ru](https://tvoy-servis.ru/remont-planshetov/) | 1 | нет | планшеты | train |  |
| usbshop44 | [usbshop44.ru](https://usbshop44.ru/remont-telefonov-noutbukov-planshetov) | 6 | нет | смешанная | train | много таблиц |
| usbshop44 | [usbshop44.ru](https://usbshop44.ru/remont-telefonov-noutbukov-planshetov/remont-planshetov) | 3 | нет | планшеты | train |  |

## Итоговая выборка

В итоговый реестр вошли 21 страница с 17 сайтов. Страница `quantumservice` осталась только в журнале отбора. Все страницы одного сайта относятся к одной выборке.

| Выборка | Сайты | Страницы | Разделы | Предложения |
| --- | ---: | ---: | ---: | ---: |
| train | 13 | 15 | 22 | 353 |
| holdout | 4 | 6 | 6 | 94 |
| Всего | 17 | 21 | 28 | 447 |

Из 454 предложений исключили 7 записей о ремонте навигаторов на HelpServis. Для оценки используются файлы `reports/category_447/evaluation_sources_447.csv` и `reports/category_447/gold_447.csv`.

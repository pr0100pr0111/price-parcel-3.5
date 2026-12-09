# Источники: список сайтов и скрининг

Черновик на день 1. Все 14 страниц проверены 2026-12-09: по записи участника отвечают 200. Это не доказывает разрешение автоматического сбора.
Машиночитаемая версия: `data/sources.csv` (ее и стоит дополнять дальше).

## Риск, который надо решить с координатором

Категория координатора: **ремонт смартфонов и планшетов**. На смешанных страницах брать только полные разделы этой категории. Предложенный финальный реестр и split находятся в config/dataset.json; таблица ниже сохраняет исходный split_draft участника для истории. Проверка владельцев ещё нужна.

В кейсе требуется **одна категория** услуг. В нашем списке смешаны телефоны, планшеты, ноутбуки и принтеры
(printservis - смартфоны и планшеты, aiti-nn - цифровая техника, askon55 - ремонт и заправка).
Пока в таблице стоит фактическая категория каждой страницы. Нужно выбрать одно из двух и зафиксировать в инструкции:

- сузить до одной категории (например, ремонт телефонов и смартфонов) и выкинуть неподходящие страницы;
- расширить категорию до ремонта мобильной и компьютерной техники и согласовать это в описании кейса.

## Таблица

| site_id | страница | таблиц на странице | JSON-LD | категория | split (черновик) | заметки |
| --- | --- | --- | --- | --- | --- | --- |
| printservis | [www.printservis.ru](https://www.printservis.ru/id/remont_telefonov_planshety/) | 3 | нет | телефоны и планшеты | holdout |  |
| usbshop44 | [usbshop44.ru](https://usbshop44.ru/remont-telefonov-noutbukov-planshetov) | 6 | нет | смешанная | train | много таблиц |
| click_s | [click-s.ru](https://click-s.ru/) | 7 | нет | смешанная | train | много таблиц |
| remont_telefonov_spb | [remont-telefonov-spb.ru](https://remont-telefonov-spb.ru/prices/) | 5 | нет | телефоны | train | много таблиц |
| kompyuternaya_spb | [kompyuternaya.spb.ru](https://kompyuternaya.spb.ru/uslugi/remont-telefonov) | 2 | да | телефоны | train | есть JSON-LD |
| repairmobile | [repairmobile.ru](https://repairmobile.ru/phones/) | 1 | да | телефоны | train | есть JSON-LD |
| dilaxy | [www.dilaxy.ru](https://www.dilaxy.ru/remont-telefonov/remont-apple-iphone/iphone-13.html) | 1 | нет | телефоны | holdout |  |
| tvoy_servis | [tvoy-servis.ru](https://tvoy-servis.ru/remont-planshetov/) | 1 | нет | планшеты | holdout |  |
| rabit | [rabit.ru](https://rabit.ru/tablet/) | 1 | да | планшеты | train | есть JSON-LD |
| astraservice | [astraservice.ru](https://astraservice.ru/remont-planshetov/) | 0 | да | планшеты | train | таблиц нет, разметка на div или JS; есть JSON-LD |
| ritmservice | [www.ritmservice.ru](https://www.ritmservice.ru/direction/telefon-remont/) | 1 | да | смешанная | train | есть JSON-LD |
| askon55 | [askon55.ru](https://askon55.ru/price/) | 5 | да | смешанная | holdout | есть JSON-LD; много таблиц |
| aiti_nn | [www.aiti-nn.ru](https://www.aiti-nn.ru/price.html) | 12 | нет | смешанная | holdout | много таблиц |
| quantumservice | [quantumservice.ru](https://quantumservice.ru/pricelist) | 0 | да | смешанная | train | таблиц нет, разметка на div или JS; есть JSON-LD |

## Что с этим делать дальше

1. Координатор утверждает категорию и split: holdout не трогаем при настройке правил.
2. На каждый сайт берем 1-3 страницы (по кейсу), в таблице пока только точки входа.
3. Для каждой страницы фиксируем URL, дату, статус загрузки и исключения - это файл sources.csv.

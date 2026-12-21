# Реестр источников

Машиночитаемый список: `config/dataset.json`; реестр пилота — `data/sources.csv`, журнал новых загрузок — `staging/sources.csv`. Распределение в конфигурации — предложенное, не окончательное: юридических владельцев нужно сверить, связанные сайты объединить в `owner_group`, сохранить подтверждение и только после этого подтвердить split 14/6.

Категория — ремонт смартфонов и планшетов в России. Для смешанных страниц вручную фиксируем только соответствующие полные разделы. Точные границы не заполняются по догадке: поля `section_name` и `section_locator` остаются пустыми до просмотра сохранённого HTML. Отложенные сайты можно архивировать, но нельзя использовать для настройки правил парсеров.

Для пилота границы уже записаны в `pages[].locator` в конфигурации. Ниже приведён исходный список сайтов.

## Предложенный список

| site_id | split | URL | owner_group | проверка владельца | раздел |
| --- | --- | --- | --- | --- | --- |
| printservis | train | [страница](https://www.printservis.ru/id/remont_telefonov_planshety/) | printservis (предварительно) | ожидает проверки | ожидает фиксации |
| usbshop44 | train | [страница](https://usbshop44.ru/remont-telefonov-noutbukov-planshetov) | usbshop44 (предварительно) | ожидает проверки | ожидает фиксации |
| click_s | train | [страница](https://click-s.ru/) | click_s (предварительно) | ожидает проверки | ожидает фиксации |
| remont_telefonov_spb | train | [страница](https://remont-telefonov-spb.ru/prices/) | remont_telefonov_spb (предварительно) | ожидает проверки | ожидает фиксации |
| kompyuternaya_spb | train | [страница](https://kompyuternaya.spb.ru/uslugi/remont-telefonov) | kompyuternaya_spb (предварительно) | ожидает проверки | ожидает фиксации |
| repairmobile | train | [страница](https://repairmobile.ru/phones/) | repairmobile (предварительно) | ожидает проверки | ожидает фиксации |
| dilaxy | train | [страница](https://www.dilaxy.ru/remont-telefonov/remont-apple-iphone/iphone-13.html) | dilaxy (предварительно) | ожидает проверки | ожидает фиксации |
| tvoy_servis | train | [страница](https://tvoy-servis.ru/remont-planshetov/) | tvoy_servis (предварительно) | ожидает проверки | ожидает фиксации |
| rabit | train | [страница](https://rabit.ru/tablet/) | rabit (предварительно) | ожидает проверки | ожидает фиксации |
| astraservice | train | [страница](https://astraservice.ru/remont-planshetov/) | astraservice (предварительно) | ожидает проверки | ожидает фиксации |
| ritmservice | train | [страница](https://www.ritmservice.ru/direction/telefon-remont/) | ritmservice (предварительно) | ожидает проверки | ожидает фиксации |
| askon55 | train | [страница](https://askon55.ru/price/) | askon55 (предварительно) | ожидает проверки | ожидает фиксации |
| aiti_nn | train | [страница](https://www.aiti-nn.ru/price.html) | aiti_nn (предварительно) | ожидает проверки | ожидает фиксации |
| quantumservice | train | [страница](https://quantumservice.ru/pricelist) | quantumservice (предварительно) | ожидает проверки | ожидает фиксации |
| helpservis | holdout | [страница](https://helpservis.ru/prajs-list-na-remont-telefonov-planshetov-i-navigatorov) | helpservis (предварительно) | ожидает проверки | ожидает фиксации |
| electronik_spb | holdout | [страница](https://electronik-spb.com/uslugi/remont-telefonov-i-planshetov) | electronik_spb (предварительно) | ожидает проверки | ожидает фиксации |
| pedant | holdout | [страница](https://pedant-novosibirsk.ru/remont-iphone-13-13mini-13pro-13promax/) | pedant (предварительно) | ожидает проверки | ожидает фиксации |
| pioneer_service | holdout | [страница](https://novosib.pioneer-service.ru/прайс-лист/) | pioneer_service (предварительно) | ожидает проверки | ожидает фиксации |
| gostsc | holdout | [страница](https://gostsc.ru/tablet/price-repair-tablet.html) | gostsc (предварительно) | ожидает проверки | ожидает фиксации |
| asc | holdout | [страница](https://kzn.asc-rem.ru/remont-planshetov) | asc (предварительно) | ожидает проверки | ожидает фиксации |

## Что закрыть перед разметкой

1. Для каждого домена зафиксировать юридическое лицо/ИП и ссылку на реквизиты или официальный документ.
2. Объединить сайты с одним владельцем в один `owner_group`; не считать франшизу доказательством независимости.
3. Подтвердить 14/6 после группировки связанных владельцев.
4. Для каждой страницы записать название раздела и устойчивый локатор (заголовок, контейнер, таблица или другой DOM-якорь).
5. После фиксации не менять split и границы, ориентируясь на результаты парсеров.

Старый реестр участника сохранён в `data/sources_legacy_2026-12-17.csv`; его `split_draft` не является источником текущего распределения.

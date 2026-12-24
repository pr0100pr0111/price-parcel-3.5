# Price Parcel — извлечение цен ремонта техники

Два метода извлечения услуг, цен и условий из HTML: A 1.4.4 (текст и регулярные выражения) и B 1.2.1 (структура HTML). Категория — ремонт телефонов и планшетов в России.

## Запуск

Python 3.12, macOS или Linux. Из корня репозитория:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
# Один раз восстановить БД из локальной копии
python -m priceparcel.store restore local_data/original.zip
python -m priceparcel.store verify
python reproduce.py --out ../priceparcel-run --gold reports/category_447/gold_447.csv --sections reports/category_447/sections_447.csv --sources reports/category_447/evaluation_sources_447.csv --benchmarks data/benchmarks.csv --restart data/restart_checks.csv
python run_app.py --data-dir ../priceparcel-run/dashboard
# Готовый итоговый расчёт с оговорками
python run_app.py --data-dir reports/final-evaluation-v1
```

Каталог запуска должен быть новым. Все 28 разделов обрабатываются из 21 сохранённого HTML, сеть не нужна. Частичные ошибки B учитываются в оценке. Для просмотра уже сохранённых результатов:

```bash
python run_app.py --data-dir reports/integrated-current
python run_app.py --data-dir reports/final-evaluation-v1
```

## Локальная SQLite

Git содержит код, правила, инструкции, схему и отчёт. **База и архивы не передаются с Git.** Для сдачи отдельно предоставьте проверяющему файл `local_data/priceparcel.sqlite3` и его SHA-256 по согласованному каналу. Проверьте сумму до подключения. Восстановление не обращается к сайтам. При отсутствии обеих копий запросите одну у координатора.

Если получена готовая база, вместо восстановления из ZIP выполните следующие команды из корня проекта.

```bash
sha256sum /path/to/priceparcel.sqlite3
python -m priceparcel.store attach /path/to/priceparcel.sqlite3
python -m priceparcel.store verify
python -m priceparcel.store backup local_data/copy.sqlite3
sha256sum local_data/priceparcel.sqlite3 local_data/copy.sqlite3
```

Команда `attach` проверяет и копирует локальный файл в новый каталог хранения. Если файл уже лежит по штатному пути, достаточно `verify`. Копирование через SQLite может изменить служебный заголовок, поэтому для каждой копии вычисляйте собственную сумму. В macOS используйте `shasum -a 256`. Восстановление из `original.zip` создаёт новую БД транзакционно. Повторный запуск сверяет существующую базу с тем же архивом без перезаписи. В архив входят исходные файлы и `inventory.json` с размерами, хэшами и найденными в коде ссылками. Вложенный `data/archive_320.zip` содержит только часть данных и для восстановления всей базы недостаточен.

Пути данных ниже и в исторических инструкциях указаны относительно выгрузки `local_data/work/`. Основной сценарий автоматически создаёт её из SQLite. Для ручного просмотра и прямых вызовов парсеров выполните следующие команды.

```bash
python -m priceparcel.store export
python -m priceparcel check-contract --kind gold --csv data/gold_standard.csv
python -m priceparcel check-contract --kind prediction --csv reports/final-evaluation-v1/predictions_a.csv
python -m priceparcel check-contract --kind prediction --csv reports/final-evaluation-v1/predictions_b.csv
python scripts/check_category_review.py --out local_data/category-check.json
python scripts/check_submission.py --root . --out local_data/submission.json
```

Для A передавайте `--root local_data/work`, для B указывайте абсолютный путь к той же папке в `--archive-root`. Манифест находится в `local_data/work/reports/category_447/evaluation_sources_447.csv`. Исходные скрипты и правила остались в проекте. Выходы новых запусков храните отдельно, например в `local_data/runs/`. Выгрузка защищена от перезаписи изменённых файлов. Если она изменена, сохраните её под другим именем перед повторным запуском. Для отдельной копии используйте `python -m priceparcel.store export local_data/inspection`.

## Финальный запуск

После подключения SQLite выберите новый каталог для результата. Команды проверяют отбор 447 предложений, запускают оба метода и добавляют 15 разборов только при совпадении записей ошибок. Исходный каталог ошибок сохраняется отдельно.

```bash
python reproduce.py --final --out local_data/final-category-447 --gold reports/category_447/gold_447.csv --sections reports/category_447/sections_447.csv --sources reports/category_447/evaluation_sources_447.csv --review-source data/review-source-v1.csv --review-folder data/review-final-v1 --review-base-gold data/gold_standard.csv --review-exclusions reports/category_447/excluded_navigator_offers.csv --benchmarks data/benchmarks.csv --restart data/restart_checks.csv
python scripts/attach_error_analysis.py --evaluation local_data/final-category-447/dashboard --analyses reports/final-evaluation-v1/analyzed_errors.csv
python run_app.py --data-dir local_data/final-category-447/dashboard
```

См. [структуру SQLite и восстановление очереди](docs/sqlite.md), [методику оценки и сверку](docs/evaluation.md) и [правила разметки](docs/labeling_guide.md).

## Структура

| Путь | Назначение |
|---|---|
| `collector/` | Сборщик с очередью 320 URL и восстановлением после ошибки |
| `parsers/parser_a/` | Текстовый парсер и тесты |
| `parsers/parser_b/` | HTML-парсер, его закреплённый нормализатор и тесты |
| `benchmark/` | Общий стенд измерений A и B |
| `priceparcel/` | Контракт CSV, оценщик, независимая сверка |
| `data/` | Подтверждённый эталон 454, HTML, манифесты, предсказания, замеры и архив 327 страниц |
| `reports/category_447/` | Эталон 447, предсказания, исторический разбор ошибок и проверка 113/447 |
| `reports/final-evaluation-v1/` | Итоговый расчёт обоих методов и обогащённый каталог ошибок |
| `reports/integrated-current/`, `reports/reviewed-current/` | Исторические предварительные оценки 438 и 454 |
| `reports/source_review/` | История исправлений эталона и разбор 18 ошибок |
| `reports/benchmark-a143/` | 48 нагрузочных запусков и доказательства перезапуска |
| `local_data/work/handover/` | Очередь, манифесты и проверки передач из SQLite |
| `dashboard/`, `tools/`, `scripts/`, `tests/` | Интерфейс, сборка результатов и проверки |

## Профильная оценка

В эталоне 454 обнаружены семь предложений о навигаторах. Для категории смартфонов и планшетов создан отдельный набор 447. В ранее проверенной двумя участниками выборке осталось 113 профильных строк (25,28%). Исходные формы и проверка подмножества сохранены. Метрики и команды запуска — [оценка категории](#финальный-запуск).

В SQLite сохранён `data/archive_320.zip` с 327 сохранёнными HTML, источниками, сборщиком и исходными свидетельствами. Команды и ограничения сетевого сбора — [сборщик](collector/README.md). Локальный офлайн-тест восстановления проверил 326 хэшей.

### Как проследить судьбу страницы

В [журнале отбора](docs/templates/sources_template.csv) `screened_at` — дата первичной проверки, `collected_at` — время загрузки HTML, `discovery` — источник URL по журналу пилота. После выгрузки откройте `local_data/work/data/archive_320.zip`.

- **Обнаружение и загрузка.** В `logs/pilot.csv` и `staging/batch/<site_id>/{source.json,requests.jsonl}` ищите URL, время, статус и ошибки. Для переходов по ссылкам указан `parent`. Все 327 страниц из `data/archive.csv` сопоставлены с журналами по URL и SHA-256.
- **Отбор.** В `audit.json` по `page_id` отмечены одна исключённая страница (`excluded`) и шесть отобранных вне очереди (`unassigned`). В `data/selected.csv` 326 страниц, в `data/benchmark_sources.csv` — 320.
- **Разбор.** Сопоставьте URL очереди с `A-320-w1-r1/run.jsonl` и `B-320-w1-r1/run.jsonl` в `local_data/work/reports/benchmark-review-v2/evidence.zip`. У каждого метода 320 исходов. У A все 320 имеют статус `saved`, у B — 188 `saved` (включая 52 с `rows=0`) и 132 `page_error` с причиной.

## Результаты

Архив включает 327 HTML, 326 выбранных разделов и 25 site_id. Нагрузочный эксперимент повторён для A 1.4.4 и B 1.2.1 на 320 разделах, в одном и двух процессах, с тремя повторами. На 320 разделах медиана A составляет 29,37 / 17,35 с, B — 33,88 / 19,52 с. Хотя бы одна цена извлечена на 218 разделах A и 136 разделах B. Повторный запуск и продолжение после прерывания дают одинаковый результат внутри каждого метода. В A сохраняются 18 повторов ключей, B зарегистрировал 132 ошибки и 52 пустых раздела. Результаты и журналы — [повторный эксперимент](reports/final_report.md#производительность-и-возобновление).

Эталон из 454 предложений подтверждён координатором. По сообщению координатора два участника независимо сверили 114 строк и согласны со значениями. Формы и проверка связности сохранены в data/review-final-v1. Девять опубликованных идентификаций сервисов установлены. По восьми оставшимся координатор принял неполные сведения, аффилированность не исключена. Итоговый расчёт сохранён, holdout ранее просматривался. Подробности и границы текущего качества — [отчёт](reports/final_report.md), [разбор сверки](reports/final_report.md#задача-и-данные).

## Проверки

```bash
python -m unittest discover -s tests -q
python -m unittest discover -s parsers/parser_a -q
python -m unittest parsers.parser_b.test_parse_tables -q
python tests/dashboard_smoke.py
python -m priceparcel check-contract --kind gold --csv data/gold_standard.csv
```

## Сдача

К открытому PR приложите код, зависимости, данные со ссылками на источники, эталон, результаты, [отчёт](reports/final_report.md), слайды и дашборд или ссылку на него. Передайте базу и SHA-256 отдельно. В описании укажите вопрос исследования, проверку качества, результаты и ограничения. По условиям кейса ревьюер — `biqiboqi` с правом записи, слияние выполняется после одобрения.

## Вклад команды

| Участник | Ответственность |
|---|---|
| u01 | Методика, оценщик, личная разметка, сверка, приёмка и сдача |
| u02 | Источники, архив, локаторы, сведения о владельцах, сборщик |
| u03 | Текстовый метод A, нормализация, восстановление и тесты |
| u04 | HTML-метод B, общий измерительный стенд, сравнение режимов |
| u05 | Эталон, организация сверки, дашборд и анализ ошибок |

Передачи: u02 `677e39f`, u03 `19d1b3d`, u04 `ecd1852`, u05 `81592ab`. История авторства участников сохранена в их ветках.

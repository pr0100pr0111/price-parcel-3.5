# Кейс 05: прайс из HTML

Сравниваем два метода извлечения услуг и цен из HTML: regex/соседний текст (u03) и HTML-структура (u04). Категория: ремонт смартфонов и планшетов. На смешанных страницах берём только свои разделы.

## Что уже есть (22.12.2026)

- Эталон: data/gold_standard.csv - 438 строк, 21 страница, 17 сайтов, 28 разделов. Подтверждено 436 строк (u05 - 401, u01 - 35); 2 варианта 1400/1800 ждут решения (needs_human_review). check_contract проходит.
- Разделы эталона: data/sections.csv (28 строк). Локаторы и SHA-256 проверены по HTML.
- Расширенный архив u02: 327 страниц, 326 разделов (23 пилотных и 303 кандидата), 25 сайтов. Ручной разметки и эталоном не являются. Механика 326 разделов проверена: 326 из 326. План Big Data: reports/u05_bigdata_plan.md, очередь: reports/u05_bigdata_queue.csv.
- Дашборд: dashboard/app.py, 5 вкладок (архив, качество, ошибки, производительность, эталон). Читает метрики оценщика, показывает precision/recall по полям и полным строкам. Демо-данных нет.
- Оценка: reports/eval-v3/ - исторический прогон на старом эталоне (308 строк). data/metrics_* и data/errors_catalog.csv пока от него. Их надо пересчитать после новых предсказаний.
- Предсказаний u03/u04 на текущем эталоне ещё нет: нужны на 438 строк / 28 разделов, строгие 14 колонок, заполненный unit.
- Сверка 25% не начата: мешают 2 неподтверждённые строки и ownership_verified (0 из 17 сайтов). Инструмент: tools/review_25.py.

## Запуск

Дашборд:

    python -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    python run_app.py

Проверки (в общей ветке, где есть свежий priceparcel):

    python -m priceparcel check-contract --kind gold --csv data/gold_standard.csv
    python -m unittest discover -s tests -v
    python -m priceparcel evaluate --strict-contract --gold data/gold_standard.csv \
        --prediction regex=data/predictions_a.csv --prediction html=data/predictions_b.csv \
        --version regex=A_VERSION --version html=B_VERSION --out reports/eval-NEW

Сверка 25% (только когда все строки confirmed):

    python tools/review_25.py check
    python tools/review_25.py prepare
    python tools/review_25.py lookup data/review-final-v1

Двое разных людей заполняют review_coord.csv и review_u05.csv по HTML. Потом:

    python -m priceparcel compare-reviews --folder data/review-final-v1
    # заполнить reconciliation_pending.csv и поправить эталон
    python -m priceparcel check-review-completion --folder data/review-final-v1 \
        --source-gold data/review-source-v1.csv --gold data/gold_standard.csv --out reports/review-final-v1.json

## Структура

| Путь | Что там |
|---|---|
| dashboard/app.py | Дашборд участника 5 |
| data/gold_standard.csv | Эталон: 438 строк, 21 страница |
| data/sections.csv | 28 разделов эталона: локатор и SHA-256 |
| data/sources.csv, data/html | Архив и реестр страниц (ветка u02) |
| data/benchmarks.csv, data/restart_checks.csv | Замеры и проверки перезапуска (ветка u02) |
| priceparcel/ | Оценка, сверка, проверка готовности |
| tools/review_25.py | Снимок, выборка 25% и подсказки, что открыть |
| reports/eval-v3/ | Историческая оценка на 308 строках |
| reports/u05_sections_review.md | Сверка разделов с №2 |
| reports/u05_bigdata_plan.md | Что берём для Big Data и как мерить |
| reports/u05_bigdata_queue.csv | 320 разделов для замеров, объёмы 40/80/160/320 |
| docs/ | Стандарт, методика, шаблоны, протокол сверки |

## Команда

| Участник | Вклад |
|---|---|
| u01 | Методика, оценщик, сверка, интеграция, отчёт |
| u02 | Сборщик, HTML-архив, источники, расширенный архив |
| u03 | Метод A: regex/соседний текст |
| u04 | Метод B: HTML-структура, производительность |
| u05 | Дашборд, шаблоны, эталон, ошибки, метрики |

## Ограничения

- 303 раздела из расширенного архива не размечены вручную: на них нельзя считать precision/recall.
- В эталоне 2 неподтверждённые строки (варианты 1400/1800) и не проверены владельцы сайтов.
- Финальных метрик и разобранных ошибок пока нет: они появятся после выгрузок методов и evaluate --final.
- Holdout не используем для настройки правил; историю его использования не скрываем.

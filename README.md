# Кейс 05: прайс из HTML

Сравниваем два метода извлечения услуг и цен из HTML: regex/соседний текст (u03) и HTML-структура (u04). Категория: ремонт смартфонов и планшетов. На смешанных страницах берём только свои разделы.

## Состояние на 22.12.2026

- Эталон: data/gold_standard.csv - 438 строк, 21 страница, 17 сайтов, 28 разделов. Подтверждено 436 (u05 - 401, u01 - 35); 2 варианта 1400/1800 остаются needs_human_review. check_contract проходит.
- Разделы эталона: data/sections.csv (28 строк), локаторы и SHA-256 проверены по HTML.
- Входы: data/evaluation_sources.csv - 28 разделов на 21 URL для качества; data/benchmark_sources.csv и data/benchmark_queue.csv - 320 разделов для Big Data (182 train, 138 holdout), объёмы 40/80/160/320. Архив и data/sources.csv взяты из u02 84abd4b.
- Расширенный архив: 327 страниц, 326 разделов (23 пилотных, 303 кандидата), 25 сайтов. 303 кандидата не эталон. Механика проверена 326/326; 6 unassigned исключены из Big Data.
- PROVISIONAL: handover/u05/provisional - train-прогон закреплённых A 1.4.2 и B 1.2.0 с оценщиком u01 4bf2fe3. Holdout не запускался. Это не финальные числа.
- Финального расчёта ещё нет: каталог reports/final-evaluation-v1 не собран, дашборд по умолчанию показывает "не готово".
- Историческая оценка: reports/eval-v3/ (308 строк старого эталона). data/metrics_* и data/errors_catalog.csv относятся к ней.
- Ошибки: 17 разобранных train-ошибок из provisional-прогона с HTML-доказательствами - handover/u05/errors_analyzed.csv.
- Сверка 25% не начата: блокируют 2 неподтверждённые строки и ownership_verified (0 из 17 сайтов). Инструмент: tools/review_25.py.

## Запуск

Дашборд (нужен каталог эксперимента):

    python -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    python run_app.py --data-dir reports/final-evaluation-v1
    # или: PP_DATA_DIR=путь python run_app.py

Сборка каталога эксперимента из выгрузок A/B:

    python tools/build_dashboard_inputs.py --out reports/final-evaluation-v1 \
      --predictions-a PATH_A.csv --predictions-b PATH_B.csv \
      --version-a VERSION_A --version-b VERSION_B \
      --evaluator PATH_TO_PRICEPARCEL_SNAPSHOT \
      --inputs-dir PATH_TO_UNPACKED_INPUTS --sections data/sections.csv \
      --review-source data/review-source-v1.csv --review-folder data/review-final-v1 \
      --benchmarks PATH --restart PATH --final

Без --final builder делает только PROVISIONAL (evaluate --strict-contract) и пишет PROVISIONAL.txt.
--final требует evaluate --final и документы человеческой сверки.

Проверки:

    python -m priceparcel check-contract --kind gold --csv data/gold_standard.csv
    python -m unittest discover -s tests -v
    python tests/dashboard_smoke.py

Сверка 25% (после всех подтверждений):

    python tools/review_25.py check
    python tools/review_25.py prepare
    python tools/review_25.py lookup data/review-final-v1 --archive-root PATH
    # два разных человека заполняют review_coord.csv и review_u05.csv
    python tools/review_25.py compare data/review-final-v1
    # человек заполняет reconciliation_pending.csv и правит эталон
    python tools/review_25.py verify data/review-final-v1

## Структура

| Путь | Что там |
|---|---|
| dashboard/app.py | Дашборд: эксперимент задаётся --data-dir/PP_DATA_DIR |
| data/gold_standard.csv, data/sections.csv | Эталон и 28 разделов эталона |
| data/evaluation_sources.csv | 28 разделов на 21 URL для качества |
| data/benchmark_sources.csv, data/benchmark_queue.csv | 320 разделов и порядок для Big Data |
| data/sources.csv | Реестр страниц u02 (23 скачанные страницы) |
| tools/review_25.py | Полный цикл сверки 25% |
| tools/build_dashboard_inputs.py | Сборка каталога эксперимента и запуск оценщика |
| handover/u05/ | Сдаваемый пакет: эталон, манифесты, решения, ошибки, pending, provisional |
| reports/eval-v3/ | HISTORICAL: оценка на 308 строках |
| docs/ | Стандарт, методика, шаблоны, протокол сверки |

## Команда

| Участник | Вклад |
|---|---|
| u01 | Методика, оценщик, сверка, интеграция, отчёт |
| u02 | Сборщик, HTML-архив, источники, расширенный архив |
| u03 | Метод A: regex/соседний текст |
| u04 | Метод B: HTML-структура, производительность |
| u05 | Дашборд, эталон, метрики, ошибки, сверка |

## Ограничения

- 303 раздела расширенного архива не размечены вручную: precision/recall на них считать нельзя.
- В эталоне 2 неподтверждённые строки (варианты 1400/1800); в 4bf2fe3 они needs_human_review. В более позднем u01 9ceea49 есть решение подтвердить их; в закреплённые входы оно пока не входит.
- ownership_verified не подтверждён; флаги не менялись.
- Provisional-ошибки и метрики надо перепроверить после финальных выгрузок A/B на train и holdout.
- Holdout не используется для настройки правил; историю его использования не скрываем.

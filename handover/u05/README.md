# Handover u05: эталон, Big Data, дашборд и сверка 25%

## Версия и входы

- Ветка: u05-dashboard, база a1b744b. Новые файлы - в этом пакете и в ветке; точные хэши файлов есть в outputs.sha256 и inputs.json.
- Закреплённые снимки: u02_archive 84abd4b, parcel_a a8bf35d (A 1.4.2), parse_b 81e9e13 (B 1.2.0), u01-evaluation 4bf2fe3 (оценщик), u05-dashboard a1b744b.
- team_finish_package и его inputs.json в загрузках и ветках не найдены. По правилам FINAL-INPUTS-1 использован fallback: gold_standard.csv и sections.csv из u05 a1b744b, sections №2 - из u02 84abd4b.
- Архив u02 84abd4b распакован в /Users/extreme/Desktop/price-parcel-inputs. SHA256SUMS: 512 файлов, ошибок 0. SHA-256 каждого HTML сверен до разбора: 326 из 326.
- Эталон: 438 строк, 21 страница, 17 сайтов, 28 разделов, 436 confirmed, 2 needs_human_review (варианты 1400/1800). check_contract проходит.
- Адаптеры: evaluation_sources.csv - 28 разделов на 21 URL; benchmark_sources.csv - 320 разделов (182 train, 138 holdout); benchmark_queue.csv - фиксированный порядок 320, объёмы 40/80/160/320. 6 unassigned и 1 внекатегорийная страница не входят.

## Что в пакете

| Файл | Что это |
|---|---|
| gold_standard.csv, sections.csv, gold_trace.csv | эталон, 28 разделов, трасса к HTML |
| evaluation_sources.csv, benchmark_sources.csv, benchmark_queue.csv | входы качества и Big Data |
| variants_1400_1800.md/.csv | лист двух человеческих решений |
| review_protocol.md, review_25.py | протокол и полный цикл сверки 25% |
| build_dashboard_inputs.py | сборка каталога эксперимента для дашборда |
| dashboard/app.py, dashboard/run_app.py, dashboard_smoke.py | дашборд и тесты |
| errors_analyzed.csv/.md | 17 разобранных train-ошибок с доказательствами |
| provisional/ | PROVISIONAL train-прогон A/B и каталог дашборда |
| pending.csv | что не сделано и кто это закрывает |
| inputs.json, outputs.sha256 | хэши входов и всех файлов пакета |

## Команды

Подготовка входа:

    git archive 84abd4b reports/expanded/archive.zip reports/expanded/sections | tar -x -C /tmp/u02
    unzip -q /tmp/u02/reports/expanded/archive.zip -d ~/Desktop/price-parcel-inputs
    cp -R /tmp/u02/reports/expanded/sections ~/Desktop/price-parcel-inputs/reports/expanded/
    cp data/evaluation_sources.csv data/benchmark_sources.csv data/benchmark_queue.csv ~/Desktop/price-parcel-inputs/data/

Закреплённые парсеры (пример A; B - так же из своего снимка):

    git archive a8bf35d Parcel_A | tar -x -C /tmp/price-parcel-pinned/parcel_a
    git archive 81e9e13 parser_B Parcel_A | tar -x -C /tmp/price-parcel-pinned/parse_b
    PYTHONPATH=/tmp/pplibs python -m Parcel_A.run_train --sources ~/Desktop/price-parcel-inputs/data/evaluation_sources.csv --output predictions_a.csv
    PYTHONPATH=/tmp/pplibs python -m parser_B.batch --sources ~/Desktop/price-parcel-inputs/data/evaluation_sources.csv --workers 1 --state b.sqlite3 --output predictions_b.csv

Сборка дашборда (PROVISIONAL, без --final):

    python tools/build_dashboard_inputs.py --out handover/u05/provisional/dashboard \
      --predictions-a handover/u05/provisional/predictions_a.csv \
      --predictions-b handover/u05/provisional/predictions_b.csv \
      --version-a 1.4.2 --version-b 1.2.0 \
      --evaluator /Users/extreme/Desktop/price-parcel-pinned/u01 \
      --note "pinned train-прогон; не финальные числа"

Финальная сборка (запускать только когда есть подтверждённый эталон, владельцы и сверка):

    python tools/build_dashboard_inputs.py --out reports/final-evaluation-v1 \
      --predictions-a PATH_A.csv --predictions-b PATH_B.csv \
      --version-a A_VERSION --version-b B_VERSION \
      --evaluator PATH_TO_U01_SNAPSHOT \
      --inputs-dir ~/Desktop/price-parcel-inputs \
      --sections data/sections.csv \
      --review-source data/review-source-v1.csv --review-folder data/review-final-v1 \
      --benchmarks PATH --restart PATH --final

Дашборд:

    python run_app.py --data-dir handover/u05/provisional/dashboard
    python run_app.py --data-dir reports/final-evaluation-v1

Из самого пакета handover/u05:

    python run_app.py --data-dir provisional/dashboard
    python tests/dashboard_smoke.py

Сверка 25% (сейчас блокируется двумя needs_human_review и владельцами):

    python tools/review_25.py check
    python tools/review_25.py prepare
    python tools/review_25.py lookup data/review-final-v1 --archive-root ~/Desktop/price-parcel-inputs
    # два разных человека заполняют review_coord.csv и review_u05.csv
    python tools/review_25.py compare data/review-final-v1
    # человек заполняет reconciliation_pending.csv и правит эталон
    python tools/review_25.py verify data/review-final-v1

## Зависимости и окружение

- Проверки и дашборд: Python 3.14.1, streamlit 1.68.0, pandas 3.1.2.
- Парсеры A/B: Python 3.12.14, beautifulsoup4 4.15.0, soupsieve; на macOS/Linux.
- Оценщик u01: только стандартная библиотека Python 3.9+.
- Проверочный запуск: macOS arm64.

## Результаты проверок

- SHA256SUMS архива: 512 файлов, 0 ошибок. HTML по манифесту: 326 из 326.
- evaluation_sources: 28 строк, 21 URL, 28 уникальных page_id; SHA всех HTML совпал.
- benchmark_sources: 320 строк, 19 сайтов, 182 train / 138 holdout; SHA всех HTML совпал.
- check-contract эталона: OK, 438 строк; трасса совпадает с разделами.
- Секции: 28 из 28; локаторы дают столько же позиций, сколько строк в эталоне.
- review-sample на временной копии 438 confirmed: 110 строк (ceil 25%). В репозитории 2 needs не менялись.
- review_25.py: prepare/compare/verify прошли на синтетическом наборе; реальный check честно блокирует 2 строки.
- Dashboard: 4 сценария (пусто, provisional, historical, final) прошли; 22 unit-теста OK; provisional-каталог открывается без исключений.
- Pinned A/B: A 22/22 train-раздела, 353 предложения; B 22/22, 319 предложений; 264 ошибки, holdout не запускался.
- builder: provisional собрал каталог; final отказал без review-source, как и должен.

## Ограничения

- Пакет координатора отсутствует: inputs.json в этом пакете составлен u05, а не координатором.
- 2 варианта 1400/1800 остаются needs_human_review по закреплённому 4bf2fe3; в более позднем u01 9ceea49 есть решение подтвердить, но оно не входит во входы.
- ownership_verified: 0 из 17; флаги не менялись, ИНН оператора ПД не выдан за владельца.
- Provisional-метрики, ошибки и 17 разборов относятся к train pinned-прогону. Holdout не запускался; после финальных выгрузок нужен повтор.
- 303 candidate-раздела не эталон; 189 повторяющихся текстов, asc - 100 из 320. Big Data - только замеры, не precision/recall.
- Финального каталога дашборда нет; по умолчанию он показывает "не готово". Старые eval-v3 помечены HISTORICAL.
- Историю прежнего просмотра holdout не скрываем; правила по нему не подбирались.

## Pending

Полный список: pending.csv. Блокеры финальной сдачи: package/inputs, 2 варианта, ownership_verified, финальные выгрузки A/B, сверка 25%, финальные benchmarks/restart.

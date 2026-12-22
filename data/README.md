# Данные проекта

Дашборд читает каталог эксперимента (--data-dir). Его собирает tools/build_dashboard_inputs.py:
metrics_by_site.csv, metrics_summary.csv, errors_catalog.csv, evaluation_manifest.json,
build_manifest.json, а при наличии benchmarks.csv и restart_checks.csv.
Если каталога нет, дашборд пишет "не готово", демо-данных нет.

## Входы

| Файл | Назначение |
|---|---|
| data/gold_standard.csv | Эталон: 438 строк, 21 страница, 17 сайтов |
| data/sections.csv | 28 разделов эталона: site_id,url,split,section_name,section_locator,sha256 |
| data/evaluation_sources.csv | 28 разделов на 21 URL; archive_path относительно каталога входов |
| data/benchmark_sources.csv | 320 разделов Big Data: 182 train, 138 holdout, 19 сайтов |
| data/benchmark_queue.csv | Порядок 320 разделов; объёмы = первые 40/80/160/320 строк |
| data/sources.csv | Реестр скачанных страниц u02; archive_path относительно каталога входов |

Каталог входов: распакованный reports/expanded/archive.zip из u02 84abd4b.
Проверка: SHA256SUMS (512 файлов) и SHA-256 каждого HTML до разбора.
Скрипты парсеров ожидают в sources обязательные поля:
site_id, split, url, section_name, section_locator, archive_path, sha256, status=downloaded,
section_status=frozen_v1.

## Формат эталона и предсказаний

Эталон: 15 колонок, UTF-8 без BOM, запятая.
site_id,split,url,section_name,row_order,service_name,price_type,amount,amount_max,currency,unit,condition,raw_text,labeled_by,annotation_status

Предсказания: 14 колонок, последняя parser_version; UTF-8 без BOM.
Подробно: docs/standard_v1.md и docs/team_csv_standard.md (в ветке координатора).

## Что где

- data/metrics_* и data/errors_catalog.csv - старый прогон eval-v3, HISTORICAL.
- reports/eval-v3 - HISTORICAL: 308 строк старого эталона.
- handover/u05/provisional - PROVISIONAL train-прогон pinned A/B; не финал.
- Финальный каталог: reports/final-evaluation-v1 (появляется после evaluate --final).

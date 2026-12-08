# Данные проекта

Сюда команда кладет CSV, которые показывает дашборд. Пока папка пустая, дашборд работает на демонстрационных данных и честно об этом пишет.

## Обязательные файлы

| Файл | Что внутри | Обязательные колонки |
| --- | --- | --- |
| `archive_stats.csv` | состав архива по сайтам | `site_id, split, found_urls, downloaded, parsed, rejected` |
| `metrics_by_site.csv` | метрики методов по сайтам | `method, site_id, split, precision, recall, exact_row_acc, name_acc, amount_acc, type_acc, cond_acc, site_success` |
| `errors_catalog.csv` | разобранные ошибки | `error_id, site_id, method, error_type, raw_text, gold_answer, method_answer, root_cause, import_impact` |
| `benchmarks.csv` | замеры скорости и памяти | `volume_pages, mode, seconds, peak_ram_mb, pages_per_sec` |

## Необязательные файлы (появятся позже)

| Файл | Когда нужен |
| --- | --- |
| `gold_standard.csv` | когда начнем разметку эталона: `site_id, split, url, row_order, service_name, price_type, amount, condition` |
| `restart_checks.csv` | когда проверим остановку и возобновление: `mode, volume_pages, stopped_at_share, duplicates, losses` |
| `sources.csv` | реестр источников: URL, дата, статус, категория |

## Правила

- Кодировка любая: UTF-8 (в том числе с BOM) и cp1251 читаются автоматически.
- Разделитель - запятая. Десятичный разделитель может быть и точкой, и запятой.
- Лишние колонки не мешают, но и не отображаются.
- Если файла нет или он битый, дашборд подставит демо-таблицу и напишет об этом сверху.
- Шаблоны со всеми колонками лежат в `docs/templates/`.

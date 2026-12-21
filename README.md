# Кейс 05: прайс из HTML

Сравниваем извлечение услуг и цен двумя методами (regex/соседний текст и HTML-структура) и проверяем обработку большого архива. Команда из пяти человек. Категория: ремонт смартфонов и планшетов в России; на смешанных страницах берем только нужные разделы.

## Состояние на 21.12.2026

- дашборд: `dashboard/app.py`, 5 вкладок (архив, качество, ошибки, производительность, эталон), фильтры по сайту, методу и выборке.
- эталон: `data/gold_standard.csv` - 307 строк с 12 страниц 12 сайтов. Это черновик u05 (`labeled_by = u05_draft_unconfirmed`, `annotation_status = needs_human_review`), нужна проверка человеком.
- оценка: `reports/eval-v1/` - метрики двух методов на этом эталоне, плюс копии в `data/metrics_by_site.csv`, `data/metrics_summary.csv`.
- ошибки: `data/errors_catalog.csv` - из них 36 разобраны (`review_status = reviewed`), остальные ждут разбора.
- парсеры: метод A (u03, regex/текст) и метод B (u04, HTML-таблицы). Предсказания на размеченных разделах собраны u05 в `data/predictions_a.csv` и `data/predictions_b.csv`.
- инструкция разметки, методика оценки, шаблоны и формы сверки - как в `docs/`.
- еще нет: подтверждения эталона человеком, независимой сверки 25%, замеров скорости и перезапуска.

## Запуск дашборда

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python run_app.py
```

Либо `streamlit run dashboard/app.py`. Если какого-то CSV в `data/` нет, вкладка просто пишет "Нет данных".

## Оценка (Python 3.9+, без внешних зависимостей)

```bash
python -m priceparcel evaluate --gold data/gold_standard.csv \
  --prediction regex=data/predictions_a.csv --prediction html=data/predictions_b.csv \
  --version regex=1.2.0 --version html=parse_tables-v0 --out reports/eval-v2
python -m priceparcel review-sample --gold data/gold_standard.csv --out data/review-v1
python -m priceparcel compare-reviews --folder data/review-v1
python -m unittest discover -s tests -v
```

Выходная папка должна быть новой, чтобы не затереть историю и ручной разбор ошибок. Оцениваются только полностью размеченные разделы; результаты вне них сохраняются отдельно. Формы сверки слепые: ответы первичного разметчика в них не подставлены.

## Структура

| Путь | Назначение |
|---|---|
| priceparcel/ | Оценка качества, сверка и проверка готовности эталона |
| dashboard/app.py | Дашборд участника 5 |
| config/dataset.json | 20 сайтов, 14 train и 6 holdout; владельцы еще проверяются |
| data/gold_standard.csv | Черновик эталона (307 строк) |
| data/predictions_a.csv, predictions_b.csv | Предсказания методов на размеченных разделах |
| data/metrics_by_site.csv, metrics_summary.csv | Метрики, посчитанные оценщиком |
| data/errors_catalog.csv | Каталог ошибок |
| data/archive_stats.csv | Состав архива участника 2 |
| data/pilot/ | Пилотный черновик координатора и формы сверки |
| docs/evaluation.md | Методика оценки и правила |
| docs/labeling_guide.md | Инструкция разметки |
| docs/templates/ | Шаблоны CSV |
| reports/eval-v1/ | Результаты оценки (метрики, ошибки, манифест) |
| reports/final_report.md | Каркас отчета |

## Команда

| Участник | Вклад |
|---|---|
| u01, координатор | Методика, оценщик, сверка, интеграция, отчет |
| u02 | Сборщик, HTML-архив, источники |
| u03 | Метод A: regex/соседний текст |
| u04 | Метод B: HTML-структура, производительность |
| u05 | Дашборд, шаблоны, эталон, каталог ошибок, метрики |

## Ограничения

- Полученные метрики - предварительные: эталон черновой, у обоих методов пустое поле `unit` (поэтому `exact_row_acc = 0`), метод B разбирает только простые таблицы из двух колонок.
- Метод A не вынес условия из сносок и по-разному обрабатывает несколько цен в одной строке.
- Владельцы сайтов не подтверждены, данных для 20 страниц и 6 holdout пока меньше.
- Holdout не используется для настройки правил; решения об автоимпорте до независимой оценки нет.

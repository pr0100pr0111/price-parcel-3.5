# Метод A 1.4.4

Реестры и архивы хранятся в локальной SQLite. Из корня проекта выполните `python -m priceparcel.store export`. Для ручных команд добавьте к путям данных префикс `local_data/work/`. Пути к коду и зависимостям прежние.

Метод основан на передаче parcel_a 19d1b3d137aadd7bc17d3599121535ba75afe10e. Версия 1.4.4 исправляет распознавание цены «от», выносит шаблоны в patterns.json и сохраняет строки по мере обработки. Текущий код и конфигурация фиксируются в freeze.

## Состав

patterns.json — шаблоны; parcel.py — извлечение; html_reader.py — HTML; normalization.py — цены; run_train.py — пакетная обработка/продолжение; adapter.py — вызов одного раздела; run_final.py — проверяемый прогон качества. verify_restart.py и test_*.py нужны для воспроизводимости сдачи. Старые benchmark_a.py/compare_train.py и CSV прежней версии не перенесены: измерительный стенд общий, история доступна по исходному коммиту.

```bash
python -m pip install -r parsers/parser_a/requirements.txt
python -m unittest discover -s parsers/parser_a -q
python -m parsers.parser_a.run_final --sources local_data/work/handover/u03_coordinator/evaluation_sources.csv --root local_data/work --sources-sha256 46c90681aca29bbbc17c8a14630532f24ce571bc308994039dc8d1d3a8c733f6 --output-dir /path/to/new-a-quality
```

Оценочные HTML находятся в `local_data/work/data/html/`. Большой архив остаётся отдельным проверяемым пакетом. При ошибке страницы обработка продолжается, повтор с --resume дозаполняет пропуски; старые checkpoint для другого кода/HTML/локатора не принимаются. Смена путей может потребовать нового выходного каталога. Один output — один процесс.

Метрики качества считает priceparcel, а не парсер. Независимая сверка людей и доказательства владельцев не подтверждаются кодом.

Контрольная точка хранит метаданные запуска и отдельные атомарные файлы завершённых разделов в каталоге рядом с CSV. После остановки --resume восстанавливает состояние и пересобирает CSV. Контрольные точки, созданные другим кодом, требуют --restart.

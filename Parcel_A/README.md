# Метод A 1.4.3

Принятый код из parcel_a 19d1b3d137aadd7bc17d3599121535ba75afe10e. Алгоритм и шесть исполняемых файлов не изменены координатором. Известное несовпадение двух хэшей первоначального freeze сохранено как история в handover/u03_coordinator; фактический текущий код фиксируется новым freeze.

## Состав

parcel.py — извлечение; html_reader.py — HTML; normalization.py — цены; run_train.py — пакетная обработка/продолжение; adapter.py — вызов одного раздела; run_final.py — проверяемый прогон качества. verify_restart.py и test_*.py нужны для воспроизводимости сдачи. Старые benchmark_a.py/compare_train.py и CSV прежней версии не перенесены: измерительный стенд общий, история доступна по исходному коммиту.

```bash
python -m pip install -r Parcel_A/requirements.txt
python -m unittest discover -s Parcel_A -q
python -m Parcel_A.run_final --sources handover/u03_coordinator/evaluation_sources.csv --root . --sources-sha256 46c90681aca29bbbc17c8a14630532f24ce571bc308994039dc8d1d3a8c733f6 --output-dir /path/to/new-a-quality
```

Корень . содержит только необходимые оценочные HTML в data/html. Большой архив остаётся отдельным проверяемым пакетом. При ошибке страницы обработка продолжается, повтор с --resume дозаполняет пропуски; старые checkpoint для другого кода/HTML/локатора не принимаются. Смена путей может потребовать нового выходного каталога. Один output — один процесс.

Метрики качества считает priceparcel, а не парсер. Независимая сверка людей и доказательства владельцев не подтверждаются кодом.

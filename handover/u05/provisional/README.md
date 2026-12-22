# PROVISIONAL train-прогон (не финал)

- Закреплённые снимки: A 1.4.2 (a8bf35d), B 1.2.0 (81e9e13), оценщик u01 4bf2fe3.
- Запуск A: python -m Parcel_A.run_train --sources .../price-parcel-inputs/data/evaluation_sources.csv --output predictions_a.csv
- Запуск B: python -m parser_B.batch --sources .../price-parcel-inputs/data/evaluation_sources.csv --workers 1 --state ... --output predictions_b.csv
- Оба метода отработали 22 train-раздела; holdout не запускался. A: 353 предложения (22/22 ok), B: 319 (22/22 ok, 0 строк на rabit/repairmobile).
- Сборка дашборда: python tools/build_dashboard_inputs.py --out handover/u05/provisional/dashboard --predictions-a handover/u05/provisional/predictions_a.csv --predictions-b handover/u05/provisional/predictions_b.csv --version-a 1.4.2 --version-b 1.2.0 --evaluator PATH_TO_U01_4bf2fe3 --note "..." 
- Итог: 264 ошибки, precision/recall только train; holdout-строки в метриках нулевые, потому что выгрузок holdout нет.
- Эти числа нельзя использовать как финальные. Каталог помечен PROVISIONAL.txt.

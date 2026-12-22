# Порядок финальной сдачи

1. Проверить `reports/source_review/confirmation_queue_117.csv` по сохранённому HTML. Листы для сверки можно восстановить командой из README кандидата. Принять область категории, варианты и общие условия. Сохранить утверждённые эталон и манифесты вместе.
2. Подтвердить группы владельцев в `config/dataset.json` по свидетельствам. Сохранить историю просмотра holdout и любые изменения split. Подробнее в `reports/coordinator_decisions/`.
3. После первичного утверждения создать независимую выборку и две формы. Заполнить их двумя разными людьми, разрешить расхождения по [протоколу](final_review_protocol.md). Для 454 строк размер выборки 114.
4. Поместить принятый эталон и разделы в `data/gold_standard.csv` и `data/sections.csv`, согласованный входной манифест в `data/evaluation_sources.csv`. Фактический новый снимок сохранить в `data/review-source-v1.csv` до сверки. Затем отработать финальный запуск:

```bash
python tools/review_25.py prepare
python tools/review_25.py lookup data/review-final-v1 --archive-root .
# После двух реальных проверок
python tools/review_25.py compare data/review-final-v1
# После разрешения расхождений и обновления gold
python tools/review_25.py verify data/review-final-v1
python reproduce.py --final --gold data/gold_standard.csv --sections data/sections.csv --sources data/evaluation_sources.csv --out ../final-run --review-source data/review-source-v1.csv --review-folder data/review-final-v1 --benchmarks data/benchmarks.csv --restart data/restart_checks.csv
```

5. Перенести фактические предсказания `../final-run/a/predictions_a.csv` и `../final-run/predictions_b.csv` в data. Каталог `../final-run/dashboard` сохранить как `reports/final-evaluation-v1`. Обновить причины ошибок, отчёт и отдельно передаваемую презентацию. Проверить весь комплект из чистой копии.
6. Запустить `python scripts/check_submission.py --root . --out ../submission-check.json`. Проверка файлов Git независима от презентации, которая передаётся отдельно. Открытый PR в main и назначенный ревьюер biqiboqi — последняя стадия перед проверкой преподавателем.

При изменении версий парсеров или очереди нагрузочные результаты требуют нового прогона. Текущий код заморожен, поэтому опубликованные 48 измерений сохраняют свою применимость к исторической очереди 320.

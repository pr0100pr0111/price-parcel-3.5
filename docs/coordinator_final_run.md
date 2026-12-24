# Порядок финальной сдачи

Финальная сдача выполнена: итоговый проект объединён в main (коммит 82ac56f). Ниже сохранён порядок работ и команды.

После подключения SQLite пути данных относятся к автоматической выгрузке `local_data/work/`. Эталон 454 и формы 114 находятся в её каталоге data. По сообщению координатора u01 и u02 независимо сверили выборку и подтвердили её. Проверка документов: reports/source_review/review_completion_active.json. Прогон с этими входами находится в reports/reviewed-current и помечен PROVISIONAL.

1. Завершить установление девяти владельцев и проверить связи между train и holdout. Сведения и ограничения: [раздел об источниках](../reports/final_report.md#задача-и-данные) и reports/source_review/readiness_after_owner_followup.json. Не утверждать, что просмотренный holdout был невидимым.
2. После обоснованного обновления config/dataset.json выполнить финальный прогон в новый каталог:

```bash
python reproduce.py --final --out ../final-run --review-source data/review-source-v1.csv --review-folder data/review-final-v1 --benchmarks data/benchmarks.csv --restart data/restart_checks.csv
```

3. Перенести фактические предсказания и каталог dashboard из финального запуска в комплект сдачи. Обновить отчёт и отдельно передаваемую презентацию. Проверить `python scripts/check_submission.py --root . --out ../submission-check.json`.
4. PR в main, ревью и merge выполнены; итоговый коммит 82ac56f.

Изменение версий парсеров или очереди требует новых замеров. Текущий код соответствует freeze эксперимента на 320 разделах.

## Профильное подмножество 447

Формальный оценщик поддерживает сохранённую проекцию исходной проверки. Он сверяет исходные ответы и решения, точное разбиение 454 на 447 и 7 исключений, неизменность полей и не менее 25% проверенных строк. Изменение выборки после просмотра holdout и его ограничения всё равно необходимо раскрывать. После завершения проверки владельцев и определения групп запуск:

```bash
python reproduce.py --final --out ../final-category-447 --gold reports/category_447/gold_447.csv --sections reports/category_447/sections_447.csv --sources reports/category_447/evaluation_sources_447.csv --review-source data/review-source-v1.csv --review-folder data/review-final-v1 --review-base-gold data/gold_standard.csv --review-exclusions reports/category_447/excluded_navigator_offers.csv --benchmarks data/benchmarks.csv --restart data/restart_checks.csv
```

Для контроля комплекта используется `python scripts/check_submission.py --root . --spec config/submission_category_447.json --out ../submission-category-447.json` после размещения финального манифеста и таблиц по указанным в конфигурации путям.

## Выполненный итоговый прогон

Координатор принял неполные сведения по восьми сайтам. Решение и ограничения: `reports/coordinator_decisions/owner_acceptance.json`, все восемь флагов `ownership_verified` остались false. Итоговая проверка отражает принятие как решение координатора, а не как установленную юридическую идентичность. История просмотра holdout и фильтрации категорий раскрыта в отчёте.

Итоговый прогон находится в `reports/final-evaluation-v1/`. Каталог содержит исходный `errors_catalog_raw.csv`, а `errors_catalog.csv` дополнен 15 привязанными к тем же записям разборами. При новом прогоне обогащение выполняется один раз:

```bash
python scripts/attach_error_analysis.py --evaluation /path/to/final-run/dashboard --analyses reports/final-evaluation-v1/analyzed_errors.csv
python scripts/check_submission.py --root . --spec config/submission_category_447.json --out /tmp/priceparcel-submission-check.json
python run_app.py --data-dir reports/final-evaluation-v1
```

Предварительная инструкция выше описывает историческое состояние до решения координатора. Результаты финального прогона и ошибки участников сохраняются без изменения парсеров.

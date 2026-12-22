# Порядок финальной сдачи

Эталон 454 и формы 114 уже находятся в data. По сообщению координатора u01 и u02 независимо сверили выборку и подтвердили её. Проверка документов: reports/source_review/review_completion_active.json. Прогон с этими входами находится в reports/reviewed-current и помечен PROVISIONAL.

1. Завершить установление девяти владельцев и проверить связи между train и holdout. Сведения и ограничения: reports/coordinator_decisions/owner_followup.md и reports/source_review/readiness_after_owner_followup.json. Не утверждать, что просмотренный holdout был невидимым.
2. После обоснованного обновления config/dataset.json выполнить финальный прогон в новый каталог:

```bash
python reproduce.py --final --out ../final-run --review-source data/review-source-v1.csv --review-folder data/review-final-v1 --benchmarks data/benchmarks.csv --restart data/restart_checks.csv
```

3. Перенести фактические предсказания и каталог dashboard из финального запуска в комплект сдачи. Обновить отчёт и отдельно передаваемую презентацию. Проверить `python scripts/check_submission.py --root . --out ../submission-check.json`.
4. Подготовить открытый PR в main, назначить biqiboqi ревьюером. Merge после одобрения.

Изменение версий парсеров или очереди требует новых замеров. Текущий код соответствует freeze эксперимента на 320 разделах.

## Профильное подмножество 447

Формальный оценщик поддерживает сохранённую проекцию исходной проверки. Он сверяет исходные ответы и решения, точное разбиение 454 на 447 и 7 исключений, неизменность полей и не менее 25% проверенных строк. Изменение выборки после просмотра holdout и его ограничения всё равно необходимо раскрывать. После завершения проверки владельцев и определения групп запуск:

```bash
python reproduce.py --final --out ../final-category-447 --gold reports/category_447/gold_447.csv --sections reports/category_447/sections_447.csv --sources reports/category_447/evaluation_sources_447.csv --review-source data/review-source-v1.csv --review-folder data/review-final-v1 --review-base-gold data/gold_standard.csv --review-exclusions reports/category_447/excluded_navigator_offers.csv --benchmarks data/benchmarks.csv --restart data/restart_checks.csv
```

Для контроля комплекта используется `python scripts/check_submission.py --root . --spec config/submission_category_447.json --out ../submission-category-447.json` после размещения финального манифеста и таблиц по указанным в конфигурации путям.

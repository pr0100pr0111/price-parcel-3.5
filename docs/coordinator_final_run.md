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

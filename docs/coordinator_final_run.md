# Финальные действия координатора

Снимки для текущих проверок: u02_archive 4cb612b, parcel_a 27956c1 (A 1.4.0), parse_b 37afb8f (B 1.2.0), u05-dashboard 820a38e. Проверки не относятся к будущим коммитам участников. Снимки получены отдельно через git archive; слияния веток не выполнялись.

## Уже сделано независимо от команды

- Строгий формат CSV, оценщик полей и полных строк, micro/macro и проверка потерь/дублей.
- Приёмка файлов с проверкой SHA-256, URL, split и разделов; поддержка отдельного многосекционного манифеста.
- Финальный режим оценки, который требует подтверждённого эталона, приёмки входов и завершённой сверки 25%.
- Перезапуск на всех 16 frozen_v1 train-разделах: A 226/226, B 224/224, без потерь/дублей/изменений; остановка после восьмого раздела. Результаты совпадают с собственными CLI участников.
- 62 межметодных расхождения с пустыми полями решения: reports/coordinator_train_comparison/disagreements.csv.
- 43 теста, включая запуск координаторского ядра в чистом Python без сторонних пакетов. Это не проверка установки полного Streamlit-проекта.

## Что ещё требует лично человека

Открыть data/raw/click_s.html и заполнить reports/coordinator_preflight/personal_review_37.csv после фактической проверки. Не заменять массово labeled_by и annotation_status на человеческое подтверждение. Согласованные варианты 1400/1800 остаются needs_human_review до отдельного решения команды. Нельзя удалять неудобные предложения из полного раздела для улучшения метрик.

После первичной ручной проверки общего набора зафиксировать неизменяемый снимок, выбрать 25% и провести две независимые проверки. Точный порядок, включая исправления итогового файла по журналу: docs/final_review_protocol.md.

## Приёмка новых файлов команды

```bash
.venv/bin/python scripts/preflight_handover.py --gold data/gold_standard.csv --sources data/sources.csv --dataset config/dataset.json --sections data/sections.csv --prediction regex=data/predictions_a.csv --prediction html=data/predictions_b.csv --out reports/preflight-final-v1.json
```

--sections необязателен, если реестр уже содержит все оцениваемые разделы. Несколько разделов одного URL должны сохраняться отдельно. Схема sections.csv: site_id,url,split,section_name,section_locator,sha256. Названия и границы не исправляются автоматически по ответам эталона.

Если проверяется фактическая база состояния, передать --state-db staging/archive_state.sqlite3. Без этого старый data/archive_state.sqlite3 рассматривается как исторический снимок, а не доказательство ошибки нового runtime: сборщик теперь использует staging. Успешная приёмка файлов сама по себе не подтверждает независимость сайтов или ручную полноту разделов.

После исправления выявленных блокеров и завершения первичной разметки:

```bash
.venv/bin/python -m priceparcel check-gold --gold data/gold_standard.csv --dataset config/dataset.json --out reports/gold-readiness-final-v1.json
```

Нужны все подтверждённые оцениваемые строки, минимум 120 / 20 разных URL / 12 сайтов, известные проверенные группы владельцев без пересечения train/holdout. Кейс не требует 12 разных владельцев: несколько сайтов одной группы допустимы в одной части выборки. Юридическую связь подтверждает координатор по свидетельствам.

## Итоговая оценка

После независимой сверки и согласования расхождений:

```bash
.venv/bin/python -m priceparcel evaluate --final --gold data/gold_standard.csv --dataset config/dataset.json --sources data/sources.csv --sections data/sections.csv --review-source-gold data/review-source-v1.csv --review-folder data/review-final-v1 --prediction regex=data/predictions_a.csv --prediction html=data/predictions_b.csv --version regex=A_VERSION --version html=B_VERSION --out reports/final-evaluation-v1
```

Подставить реальные версии. Оба метода должны быть разными реализациями на одном архиве и одинаковых размеченных разделах. Флаг --final включает строгий контракт и проверку документов; не удостоверяет реальную работу людей и завершение Big Data. Для предварительных расчётов остаётся evaluate --strict-contract без --final. Итоговый запуск всегда сохраняется в новом каталоге.

Проверить минимум 15 актуальных ошибок с причинами, последствиями и способом исправления. 62 расхождения между A/B не являются подтверждёнными ошибками; старые 37 разобранных записей относятся к прежним версиям.

## Перезапуск и диагностика без holdout

```bash
.venv/bin/python scripts/check_archive_restart.py --snapshots ../readiness-audit-latest --scope train --out ../restart-train-next
.venv/bin/python -m priceparcel compare-runs --strict-contract --baseline reports/coordinator_train_restart/a_continuous/predictions.csv --resumed reports/coordinator_train_restart/a_resumed/predictions.csv --out reports/a-restart-next.json
```

Аналогично для B. Два пустых CSV не считаются успехом. Обвязка сохраняет завершённые разделы атомарно и проверяет код, HTML и локатор. Это не собственное продолжение внутри алгоритмов участников. Остановка посреди записи и продолжение после ошибки отдельной страницы требуют отдельного эксперимента. В текущем train-прогоне эти проверки не заявляются.

Для сравнения методов без назначения одного эталоном:

```bash
.venv/bin/python scripts/compare_method_outputs.py --a data/predictions_a.csv --b data/predictions_b.csv --out reports/method-disagreements-next
```

## Big Data и сдача

От команды нужны сотни страниц с десятков сайтов, последовательный/многопроцессный разбор, время, пиковая память всех процессов и страницы/сек на нескольких объёмах; проверки потерь/дублей и продолжения после ошибки. Не подменять эти результаты 23 страницами и локальным воспроизведением HTTP.

Зафиксировать историю доступа к holdout: в старых материалах его метрики уже есть. Повторный запуск на той же выборке нельзя представлять первым независимым тестированием; правила по нему не подбирать.

После получения окончательных материалов обновить дашборд из одного запуска, отчёт, готовые слайды и README. Проверить установку всего объединённого проекта в чистом окружении. Для сдачи использовать docs/submission_checklist.md и docs/final_pr_template.md. Merge, публикация или изменение PR и push не выполняются этими инструментами.

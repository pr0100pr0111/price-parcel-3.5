# Поправки координатора к передаче №5

Источник компонентов: u05-dashboard 81592ab94be78c305424bc330b83d98e4ea7ffa6. Исходная ветка не менялась и не объединялась. Здесь приняты дашборд, launcher, smoke-тесты и оценочный манифест; исправленные инструменты находятся в tools/ корня координаторской ветки. Полный старый пакет и его устаревшие входы не дублируются.

## Исправления

- build_dashboard_inputs.py проверяет review-folder через is_dir, а review-source — как файл. До исправления любой настоящий каталог сверки отклонялся.
- --sources имеет приоритет; --inputs-dir выбирает data/evaluation_sources.csv, затем старый data/sources.csv. Не нужно переименовывать архивные входы.
- В --final обязательны benchmarks и restart, их наличие проверяется до расчёта. Режим не обходит evaluate --final и не выставляет человеческие статусы.
- При отсутствии интегрированного data/gold_standard.csv по умолчанию используется согласованный кандидат reports/coordinator_delivery/review_source_candidate_438.csv; sections берётся из этой передачи. Явные аргументы имеют приоритет.
- review_25.py разрешает относительные пути до перехода во временный cwd, использует координаторский evaluator по умолчанию, создаёт родительский каталог снимка и проверяет хэш/наличие уже созданных форм. Временные каталоги удаляются.
- Очередь Big Data не копируется повторно: использовать handover/u02_order_fix/data/benchmark_sources.csv и benchmark_queue.csv. Старая очередность из пакета №5 больше не применяется.

## Запуск

Из корня u01-evaluation, с установленными requirements.txt:

```bash
python tools/build_dashboard_inputs.py --help
python tools/review_25.py check
python tools/review_25.py prepare --snapshot reports/coordinator_delivery/review_source_candidate_438.csv --out reports/coordinator_delivery/review_110
python tools/review_25.py lookup reports/coordinator_delivery/review_110 --archive-root /path/to/unpacked-u02-corrected
python handover/u05_coordinator/run_app.py --data-dir /path/to/experiment
python handover/u05_coordinator/tests/dashboard_smoke.py
```

lookup использует приложенный evaluation_sources.csv и sections.csv, не требует их размещения в data/ общей ещё не собранной ветки. Указать фактический корень распакованного архива.

Пример финальной сборки после завершения реальных проверок (подставить фактические версии и пути):

```bash
python tools/build_dashboard_inputs.py --final --out reports/final-evaluation-v1 \
  --gold data/gold_standard.csv --dataset config/dataset.json \
  --inputs-dir /path/to/unpacked-u02-corrected --sections handover/u05_coordinator/sections.csv \
  --review-source reports/coordinator_delivery/review_source_candidate_438.csv \
  --review-folder reports/coordinator_delivery/review_110 \
  --predictions-a data/predictions_a.csv --predictions-b data/predictions_b.csv \
  --version-a A_VERSION --version-b B_VERSION --evaluator . \
  --benchmarks data/benchmarks.csv --restart data/restart_checks.csv
```

Каталог out должен быть новым. Пока формы пусты и владельцы не подтверждены, реальная финальная сборка должна отказать. Без --final допускается предварительная сборка со строгим форматом и отметкой PROVISIONAL. Пустые результаты на ещё не запускавшемся holdout нельзя интерпретировать как измеренное качество метода.

## Проверки

53 unit/integration-теста проходят в рабочем и чистом Python-окружении. Сквозной тест использует временные синтетические подтверждения и реальные вызовы финального оценщика: каталог сверки принимается, манифест evaluation_sources находится без sources.csv, создаётся FINAL build_manifest. Синтетика не записывается в исследовательские CSV.

Дашборд проходит четыре AppTest-сценария: отсутствующие данные, provisional, historical, final. Это проверка интерфейса, не финальная оценка проекта.

Реальные reviewer/checked и независимая сверка не заполнялись. Новая проверка владельцев, исправления методов или финальные замеры не заявляются. Участнику №5 не требуется исправлять эти интеграционные ошибки или снова взаимодействовать с Git. Человеческую сверку по-прежнему должны выполнить два реальных человека; вторым может быть другой участник.

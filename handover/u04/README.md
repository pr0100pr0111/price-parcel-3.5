# FINAL-INPUTS-1 · передача участника 4

Рабочая ветка — `parse_b`. Версии правил B 1.2.0 (`81e9e13`) и A 1.4.2
(`a8bf35d`). A загружается из отдельного снимка через `parse_html`.
Код извлечения B и A остался побайтно прежним. Адаптер меняет подачу входов,
использует явный split и сохраняет независимую контрольную точку на раздел.
[freeze.json](freeze.json) фиксирует хэши до чтения holdout.

## Подготовка входов

Ниже команды для полученной из Git передачи. Исходного ZIP координатора в
локальных загрузках не было. Выгрузка использует точный архив `84abd4b`,
эталон и разделы `a1b744b`, адаптер качества из передачи `677e39f` участника 2
и поправку очереди координатора `2245d6a`. У адаптеров есть дополнительные
служебные поля и другие файловые SHA-256. Проверены их опубликованные хэши,
все 320 позиций координаторской очереди и совпадение всех ключей, локаторов
и HTML-хэшей 28 разделов качества с исходным `sections.csv`.

```bash
git fetch origin
run_dir="$(mktemp -d)"
mkdir -p "$run_dir"/{archive,a,delivery,coordinator}
git show 84abd4b:reports/expanded/archive.zip > "$run_dir/archive.zip"
printf '%s\n' "f074213fc9f17bb04f3506f2f9fd989c41d6d7badb74535b047dab32888fd8f7  $run_dir/archive.zip" | shasum -a 256 -c -
unzip -q "$run_dir/archive.zip" -d "$run_dir/archive"
git show 677e39f:handover/u02/u02_FINAL-INPUTS-1.zip > "$run_dir/delivery.zip"
printf '%s\n' "e742cdf3e9f2475bde67cb732de0856f04bf9cb9d5138f958875b593e54c6f48  $run_dir/delivery.zip" | shasum -a 256 -c -
unzip -p "$run_dir/delivery.zip" data/evaluation_sources.csv > "$run_dir/archive/data/evaluation_sources.csv"
git show a1b744b:data/sections.csv > "$run_dir/archive/data/sections.csv"
git show a1b744b:data/gold_standard.csv > "$run_dir/archive/data/gold_standard.csv"
git archive a8bf35d Parcel_A | tar -xf - -C "$run_dir/a"
git archive 2245d6a handover/u02_order_fix | tar -xf - -C "$run_dir/coordinator"
fix="$run_dir/coordinator/handover/u02_order_fix"
cp "$fix/data/"benchmark_*.csv "$run_dir/archive/data/"

python3 -m venv "$run_dir/venv"
source "$run_dir/venv/bin/activate"
python -m pip install -r requirements.txt
python -m pip install beautifulsoup4==4.15.0 soupsieve==4.1.6 psutil==7.2.2
python -m unittest parser_B.test_parse_tables
python -m parser_B.final_verify --archive-root "$run_dir/archive" \
  --inputs-lock "$fix/coordinator_inputs.json" \
  --reference-queue "$fix/coordinator_benchmark_queue.csv" \
  --a-snapshot "$run_dir/a" --output "$run_dir/freeze.json"
```

## Выгрузка качества

```bash
python -m parser_B.batch --canonical "$run_dir/archive/data/evaluation_sources.csv" \
  --archive-root "$run_dir/archive" --split all --workers 2 \
  --state "$run_dir/evaluation.sqlite3" --output "$run_dir/predictions_b.csv" \
  > "$run_dir/evaluation.stdout" 2> "$run_dir/evaluation.jsonl"
```

Код выхода 2 означает частичный результат с ошибками отдельных разделов.
Повторный запуск с тем же состоянием проверяет уже сохранённые HTML и
возобновляет оставшиеся работы. Эталон используется только для проверки хэша
входов. Подгонки и подсчёта качества по нему нет.

## Измерения

```bash
python -m parser_B.final_benchmark --archive-root "$run_dir/archive" \
  --sources "$run_dir/archive/data/benchmark_sources.csv" \
  --a-snapshot "$run_dir/a" --freeze "$run_dir/freeze.json" \
  --repeats 3 --out "$run_dir/measurements"
```

На каждом объёме берётся заданный префикс 40, 80, 160 или 320 реальных
разделов. Границы wall time одинаковы: запуск Python, чтение и хэширование
HTML, разбор, запись checkpoint и итогового CSV. Скорость включает попытки
разбора, в том числе ошибки и пустые страницы. RSS — выборочная сумма
родительского и дочерних процессов каждые 10 мс. Разделяемая память может
учитываться несколько раз. Сравнение использует порядок, полные поля CSV,
число потерянных и лишних строк, дубли ключей и позиции ошибок.

Пакетный запуск поддерживает macOS/Linux, на Windows нужен WSL из-за
`fcntl.flock` и сигналов группам процессов. Для нового снимка A передайте
другой `--a-snapshot` в проверку и измерение и сохраните новый freeze.
Данные старых синтетических прогонов 16/50/150/300 остаются в
[reports/parser_b_handover](../../reports/parser_b_handover/README.md).
Реальные замеры не используют синтетические повторы.

История holdout: до FINAL-INPUTS-1 Б уже запускался на архиве участника 2
и выдал 86 holdout-записей. Здесь версии зафиксированы до разбора и
результаты holdout не использованы для настройки. Строки benchmark
не считаются ручным эталоном. Решение о допуске остаётся за координатором.

## Фактические результаты

- [Выгрузка Б](predictions_b.csv) прошла строгую проверку CSV координатора
  `4bf2fe3`. В ней 346 строк (319 train, 27 holdout) без дублей ключей.
  Из 28 разделов 24 дали предложения, три пустых, один с ошибкой.
  [Разделы и статусы](evaluation_sections.csv) · [Манифест запуска](run_manifest.json).
- [Три замера каждого режима](benchmarks.csv) на macOS 26.2 arm64,
  Python 3.13.1, 8 логических ядрах и 8 ГиБ ОЗУ. На 320 попытках
  A ускорился с 24,72 до 15,95 с, B — с 26,62 до 16,03 с. Время B включает
  132 ошибки и 52 пустых раздела. Время A измерено при 5 852 строках,
  без пустых или ошибочных страниц. Сравнение скорости не уравнивает охват.
- [Сравнения](comparisons.json) содержат хэши CSV, позиции ошибок и сводки
  контрольных точек. Для каждого метода последовательный, параллельный и
  возобновлённый CSV побайтно совпали с его базовым запуском. На 320 разделах
  A сохранил 18 исходных повторов ключей, B — ноль. Возобновление не добавило
  дублей и не потеряло строки. Проверки остановки использовали префикс 40.
- В [архиве журналов](run_logs.zip) сохранены stdout и stderr каждого
  измерения, сценариев восстановления, выгрузки и проверок. Все три
  регрессионных теста B прошли. Ошибки, незакрытые вопросы и конкретные
  действия координатора перечислены в [pending.csv](pending.csv).

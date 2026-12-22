# Отчёт по парсеру A 1.4.2

## Результаты

- Пилот: 37 из 37 предложений, все оцениваемые поля совпали.
- Тесты: 65 из 65.
- Train: 17 разделов, 16 URL, 14 сайтов, 247 предложений. CSV соответствует стандарту команды, версия 1.4.2.
- Парсер B обработал те же разделы и получил 245 предложений.
- Новый эталон содержит 353 train-строки (351 confirmed, 2 needs_human_review). На 6 совпадающих разделах получено 79/79 совпадений по всем полям (77 подтверждённых строк). Остальные 168 строк A и 274 строки эталона вне пересечения ключей разделов: точность всего train пока не оценена.
- Holdout не запускался.

## Правила

Парсим сохранённый HTML только по train-манифесту и указанным локаторам. Поддерживаем таблицы, списки и карточки. Нормализуем цены, валюту, единицы и условия по стандарту команды. Сноски связываем по маркеру; неизвестные условия не придумываем. Разные варианты цены сохраняем отдельно. Бесплатная диагностика при ремонте и платная без ремонта - два предложения. После каждого раздела сохраняем результат и состояние запуска. Ошибка одной страницы не останавливает остальные. Повторный запуск с --resume обрабатывает незавершённые разделы и ошибки; при изменении кода или входов требуется --restart. Один выходной файл - один процесс.

## Проверка восстановления

| Сценарий | До продолжения | После продолжения |
| --- | --- | --- |
| Обычный запуск | 247 | 247 |
| Принудительная остановка процесса | 82 (3 раздела) | 247 |
| Отсутствующий HTML | 235 (16 разделов) | 247 |

В обоих случаях итоговые CSV и аудиты совпали с обычным запуском побайтно. Потери, дубли и изменения строк - 0. При остановке использован SIGKILL, код выхода -9; при ошибке страницы код 1. Это проверка остановки процесса, не отключения питания. Исходные журналы и JSON сравнений собраны в restart.log, журнал тестов - tests.log.

## Ошибки и ограничения

- click_s: два варианта цены 1400/1800 за замену дисплея планшета. Названия синхронизированы с эталоном; оба варианта пока needs_human_review.
- usbshop44: в разделах телефонов (row_order=12) и планшетов (row_order=11) есть маркер ***, но расшифровки в HTML нет. Нужна ручная проверка.
- printservis: A выделяет бесплатную диагностику при ремонте и платную от 500 без ремонта; B выдаёт одну позицию.
- ritmservice: A выделяет бесплатную диагностику при ремонте и платную за 2000 без ремонта; B выдаёт одну позицию.
- На пяти нетабличных разделах получено 62 предложения (repairmobile 16, dilaxy 3, rabit 25, astraservice 11, quantumservice 7). На трёх страницах вообще без таблиц - 21 предложение. Количество совпало с числом выбранных блоков; поля всех карточек требуют оценки по согласованному эталону.
- Не совпадают названия или границы 11 разделов A/B и эталона: dilaxy, два раздела kompyuternaya_spb, printservis, quantumservice (нет раздела по URL в эталоне), rabit, repairmobile, ritmservice, tvoy_servis, два раздела usbshop44. Нужны общий манифест и подтверждение границ от №2 и №5; дополнительные разделы aiti_nn и remont_telefonov_spb также требуют согласования. A по неутверждённым границам не подгонялся.

## Команды запуска

Из корня своей ветки (macOS/Linux/Git Bash):

```bash
python3 -m pip install -r Parcel_A/requirements.txt
python3 -m unittest discover -s Parcel_A -v
```

Для воспроизведения отчёта использовались снимки архива и пилота. Их можно извлечь без объединения чужих веток:

```bash
git fetch origin
archive_dir="$(mktemp -d)"
pilot_dir="$(mktemp -d)"
run_dir="$(mktemp -d)"
git archive 4cb612bfbabef7697a548e712867af674c836913 data/sources.csv data/html/train | tar -xf - -C "$archive_dir"
git archive 1f2029d54f49d83afc6706159cc6e7c2dd41e49a data/pilot/sections_u01.json data/pilot/gold_u01_standard.csv data/raw/click_s.html docs/team_csv_standard.md priceparcel | tar -xf - -C "$pilot_dir"
python3 -m Parcel_A.run_train --sources "$archive_dir/data/sources.csv" --pilot "$pilot_dir/data/pilot/sections_u01.json" --output "$run_dir/train.csv"
python3 -m Parcel_A.run_train --pilot "$pilot_dir/data/pilot/sections_u01.json" --output "$run_dir/pilot.csv"
PYTHONPATH="$pilot_dir" python3 -m priceparcel check-contract --kind prediction --csv "$run_dir/train.csv"
PYTHONPATH="$pilot_dir" python3 -m priceparcel evaluate --strict-contract --gold "$pilot_dir/data/pilot/gold_u01_standard.csv" --prediction regex="$run_dir/pilot.csv" --version regex=1.4.2 --out "$run_dir/pilot-eval"
python3 -m Parcel_A.verify_restart --sources "$archive_dir/data/sources.csv" --pilot "$pilot_dir/data/pilot/sections_u01.json" --output-dir "$run_dir/restart"
PYTHONPATH="$pilot_dir" python3 -m priceparcel compare-runs --strict-contract --baseline "$run_dir/train.csv" --resumed "$run_dir/restart/stopped.csv" --out "$run_dir/stopped_compare.json"
PYTHONPATH="$pilot_dir" python3 -m priceparcel compare-runs --strict-contract --baseline "$run_dir/train.csv" --resumed "$run_dir/restart/page_error.csv" --out "$run_dir/page_error_compare.json"
```

Для продолжения обычного запуска повторить команду с --resume. Для нового запуска с тем же путём - --restart. Если старых commit-объектов нет, получить соответствующие исходные файлы у участников №1 и №2 и проверить хэши. Новый манифест требует нового прогона.

Сравнение с B и эталоном (пути заменить на реальные):

```bash
python3 -m Parcel_A.compare_train --a "$run_dir/train.csv" --b /path/to/predictions_b_train.csv --gold /path/to/gold_standard.csv --out "$run_dir/comparison"
PYTHONPATH="$pilot_dir" python3 -m priceparcel evaluate --strict-contract --gold "$run_dir/comparison/common_gold.csv" --prediction regex="$run_dir/comparison/common_a.csv" --version regex=1.4.2 --out "$run_dir/comparison/metrics"
```

## Замеры для участника №4

Метод разбора HTML: Parcel_A.parcel.parse_html; обработка архивного раздела: Parcel_A.run_train.process_section. Для замеров полного пакетного запуска подготовлен benchmark_a.py. Он учитывает время, скорость и пик суммарного RSS процессов (выборки каждые 10 мс, разделяемая память может учитываться повторно).

```bash
python3 -m pip install psutil==7.2.2
python3 -m Parcel_A.benchmark_a --sources "$archive_dir/data/sources.csv" --out /tmp/measure-a16 --dataset real_train
python3 -m Parcel_A.benchmark_a --sources /path/to/b-generated/data/sources.csv --out /tmp/measure-a50 --dataset synthetic_repeats
```

Вторая команда использует манифест повторов из parser_B.benchmark.snapshot. Папка --out должна быть новой.

| Набор | Страниц | Предложений | Время, с | Пик RSS, МиБ | Страниц/с |
| --- | ---: | ---: | ---: | ---: | ---: |
| Реальный train без пилота | 16 | 226 | 0,891 | 36,03 | 17,96 |
| Искусственные повторы | 50 | 744 | 2,451 | 41,39 | 20,40 |

Окружение: Linux x86_64, Python 3.12.16, beautifulsoup4 4.15.0, soupsieve 4.1.6, psutil 7.2.2. Все замеры A последовательные (1 процесс). Для итогового сравнения №4 должен повторить A/B на одной машине, одинаковых входах и нескольких объёмах; текущие замеры B на macOS с A напрямую несопоставимы. Реальный расширенный архив ожидается от №2.

## Входные данные

- SHA-256 sources.csv: `1111c58ab0efcd422bf8a3051d29ea51e2e1a238ff78bb03a5e10b6cd2026513`. Все 16 HTML прошли сверку хэшей.
- SHA-256 data/predictions_a.csv: `818974e1aa9b6e2ef3a577f40706f86ada0b7fe632ddc3547e56b8c408a2e585`.
- Версия парсера не изменена. Общий финальный манифест ожидает согласования №2 и №5. После согласования повторить train; holdout только по разрешению координатора, без подгонки по нему.
- Результаты приведены из ранее выполненных проверок, новые запуски при объединении отчётов не проводились. Хэш коммита передаётся отдельно после push своей ветки.

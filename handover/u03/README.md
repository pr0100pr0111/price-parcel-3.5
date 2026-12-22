# Участник 3 — A 1.4.3

## Результат

| Набор | Разделы | Предложения | Ошибки/пустые |
|---|---:|---:|---:|
| Train | 22 | 353 | 0 |
| Holdout | 6 | 82 | 0 |
| Всего | 28 | 435 | 0 |

21 URL. Все CSV прошли строгий check-contract: 14 колонок, UTF-8 без BOM, версия 1.4.3. 71/71 тестов. Предварительная сверка train оценщиком №1: 353 сопоставлены, 315/353 точных строк, 38 записей расхождений. Эталон 438 строк (436 confirmed, 2 needs_human_review); эти числа не итоговая независимая точность. На holdout алгоритм не настраивался; координатор предупреждал о прежнем просмотре holdout.

## Код и входы

Исходный A: a8bf35da62db6a122baa10c51410214f8d08ec89. В A 1.4.3 до первого holdout исправлены имя услуги в явно выделенном столбце и условия стоимости запчастей в карточках. Файл freeze.json — фактическая первая заморозка. Хэш кода `81d37243cb876e099573a3ac3c1aedefed1f8b5d6c1b2d41a853486c8e331e6b`. Все шесть замороженных файлов неизменны при повторной проверке.

Вместо отсутствующего исходного team_finish_package сначала восстановлен манифест по правилам координатора, затем из официальной передачи №2 (677e39fb7f7d46c39ae72eb9e17666f0fc8d4110) получен приложенный evaluation_sources.csv. Сравнение всех 28 объектов источников (порядок, split, локатор, имя, путь, SHA-256 и прочие поля, используемые A) дало полное совпадение. Повтор с замороженным A на манифесте №2 дал побайтно те же CSV и аудит. Различаются байты самого манифеста из-за представления и служебных колонок. Оригинальный evaluation_sources.csv, указанный в coordinator_inputs.json, не получен: его SHA-256 fa25aa69dc09f4a5dcc85ca0dbddf904ba66e88c2f40cbe2375448e6a60d1e73; SHA манифеста №2 — 46c90681aca29bbbc17c8a14630532f24ce571bc308994039dc8d1d3a8c733f6. Gold и sections №5 совпадают с официальными хэшами.

Точные снимки и все хэши — run_manifest.json. Исправленная очередь benchmark взята у координатора (2245d6a5b040a4d6a9bb4c71c47e129ee05ef049): проверены все 320 HTML по SHA-256 и совпадение порядка page_id. Основной прогон не использует gold.

## Установка и воспроизведение

Python 3.12.16, Linux; версии зависимостей в checks.log. Команды из корня parcel_a (macOS/Linux):

```bash
python3 -m pip install -r Parcel_A/requirements.txt
python3 -m unittest discover -s Parcel_A -v
git fetch origin u02_archive u01-evaluation
snap="$(mktemp -d)"
dataset="$(mktemp -d)"
coord="$(mktemp -d)"
out="$(mktemp -d)"
git archive 84abd4bd8f6d9f4e247c03f70275bd070eeb93bc reports/expanded/archive.zip reports/expanded/archive.sha256 | tar -xf - -C "$snap"
(cd "$snap" && shasum -a 256 -c reports/expanded/archive.sha256)
unzip -q "$snap/reports/expanded/archive.zip" -d "$dataset"
git archive 4bf2fe3640ccb51ebf1fc601e27f9fadc86e1bbe priceparcel | tar -xf - -C "$coord"
python3 -m Parcel_A.run_final --sources handover/u03/evaluation_sources.csv --root "$dataset" --sources-sha256 46c90681aca29bbbc17c8a14630532f24ce571bc308994039dc8d1d3a8c733f6 --output-dir "$out/quality"
for f in predictions_a.csv predictions_a_train.csv predictions_a_holdout.csv; do
  PYTHONPATH="$coord" python3 -m priceparcel check-contract --kind prediction --csv "$out/quality/$f"
  cmp "$out/quality/$f" "handover/u03/$f"
done
cmp "$out/quality/predictions_a_audit.csv" handover/u03/audit.csv
python3 -m Parcel_A.verify_restart --sources handover/u03/evaluation_sources.csv --root "$dataset" --output-dir "$out/restart"
for f in stopped page_error; do
  PYTHONPATH="$coord" python3 -m priceparcel compare-runs --strict-contract --baseline "$out/restart/baseline.csv" --resumed "$out/restart/$f.csv" --out "$out/restart/${f}_compare.json"
done
```

Для продолжения использовать ту же команду с --resume. Checkpoint служебный, зависит от путей и кода; хранится в выходном каталоге, а не в Git. Один output — один процесс. Код при holdout не менять; новая версия правил требует решения координатора.

Воспроизведение предварительной сверки только train (используется отдельно от парсера):

```bash
git fetch origin u05-dashboard
git show a1b744b7c06ced396c02a859e4f37c7dd8d4e607:data/gold_standard.csv > "$out/gold.csv"
python3 -c 'import csv,sys; f=open(sys.argv[1],encoding="utf-8-sig",newline=""); r=csv.DictReader(f); g=open(sys.argv[2],"w",encoding="utf-8",newline=""); w=csv.DictWriter(g,fieldnames=r.fieldnames); w.writeheader(); w.writerows(row for row in r if row["split"]=="train"); f.close(); g.close()' "$out/gold.csv" "$out/gold_train.csv"
PYTHONPATH="$coord" python3 -m priceparcel evaluate --strict-contract --gold "$out/gold_train.csv" --prediction A="$out/quality/predictions_a_train.csv" --version A=1.4.3 --out "$out/train_eval"
```

## Проверки восстановления

SIGKILL: 3 раздела, 98 строк до остановки; после — 353. Ошибка HTML: 21 раздел, 324 строки; после восстановления — 353. Повтор без изменений и оба возобновления дали те же CSV/аудиты, без пропусков и дублей. Старые checkpoint после изменения кода, HTML и локатора отвергнуты. Все эксперименты выполнены снова на передаче №2, настоящий процесс завершён SIGKILL, ошибки на копии архива. Полный повтор all также совпал. Логи — restart.log и checks.log, частичные результаты, строгие сравнения и предыдущие результаты 1.4.2 — evidence.zip.

## Адаптер для №4

Один HTML:
```python
from Parcel_A.adapter import parse_section

rows = parse_section(html_bytes, site_id, split, url, section_name, locator)
```

Для реальной очереди:
```python
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from Parcel_A.run_train import source_sections, process_section

if __name__ == "__main__":
    sections = source_sections(Path("benchmark_sources.csv"), "all", Path("/path/to/archive"))[:40]
    sequential = [process_section(section) for section in sections]
    with ProcessPoolExecutor(max_workers=2) as pool:
        parallel = list(pool.map(process_section, sections))
    assert sequential == parallel
```

Использовать исправленный benchmark_sources.csv из 2245d6a, путь handover/u02_order_fix/data/benchmark_sources.csv, и соответствующий benchmark_queue.csv. Реальные первые 40: одно- и двухпроцессный результат совпал, 689 предложений, 0 ошибок. Это проверка адаптера, не оценка качества и не финальный замер. №4 проводит замеры на 40/80/160/320 строках. Не сравнивать времена Linux и macOS напрямую.

## Оставшиеся вопросы

Train: 38 записей расхождений оценщика и 4 предупреждения (сноски ***, варианты 1400/1800). Исходные строки, причины и решения — train_suspicions.csv. Общие немаркированные примечания о стоимости работ сохранены согласно стандарту, а не удалены ради совпадения с эталоном. Оригинальный хэш манифеста качества из пакета координатора ещё не подтверждён; ручной допуск — координатору. См. pending.csv.

SHA-256 всех переданных файлов — SHA256SUMS. Итоговый Git-хэш предоставляет владелец после коммита и push своей ветки; чужие ветки не объединялись. Дубликаты аудитов, полный checkpoint и вспомогательные скрипты прошлого комплекта не нужны для коммита; фактические доказательства сохранены в evidence.zip.

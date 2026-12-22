import argparse
import csv
import hashlib
import json
import os
import sys
from pathlib import Path

from bs4 import __version__ as bs4_version
from soupsieve import __version__ as soupsieve_version

if __package__:
    from .parcel import VERSION, parse_html, write_csv
else:
    from parcel import VERSION, parse_html, write_csv


def source_sections(sources):
    """Читаем таблицу сборщика и отбираем нужные разделы."""
    root = sources.resolve().parent.parent
    sections = []
    with sources.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        required = {
            "archive_path", "url", "site_id", "split", "status", "sha256",
            "section_name", "section_locator", "section_status",
        }
        if not required.issubset(reader.fieldnames or []):
            raise ValueError("Манифест не содержит согласованных разделов")

        for row in reader:
            if row["split"] != "train" or row["section_status"] != "frozen_v1":
                continue
            error = ""
            locator = None
            if row["status"] != "downloaded":
                error = "Замороженный train-раздел не скачан"
            elif not row["archive_path"] or not row["sha256"]:
                error = "Нет архива или SHA-256"
            else:
                try:
                    locator = json.loads(row["section_locator"])
                    if not isinstance(locator, (dict, str)) or not locator:
                        raise ValueError("Пустой или неверный локатор")
                except (TypeError, ValueError) as exc:
                    error = f"Ошибка локатора: {exc}"

            sections.append({
                "site_id": row["site_id"],
                "url": row["url"],
                "section_name": row["section_name"],
                "path": root / (row["archive_path"] or ""),
                "sha256": row["sha256"],
                "locator": locator,
                "collected_at": row.get("collected_at", ""),
                "validation_error": error,
            })
    return sections


def pilot_sections(manifest):
    """Читаем описание пилотных разделов click_s."""
    spec = json.loads(manifest.read_text(encoding="utf-8"))
    root = manifest.resolve().parent.parent.parent
    if spec.get("split", "train") != "train":
        raise ValueError("Пилот должен принадлежать train")

    sections = []
    for section in spec["sections"]:
        sections.append({
            "site_id": spec["site_id"],
            "url": spec["url"],
            "section_name": section["section_name"],
            "path": root / spec["archive_path"],
            "sha256": spec["source_sha256"],
            "locator": section["section_locator"],
            "explicit_note": section.get("footnote", ""),
        })
    return sections


def collect_sections(sources, pilot):
    all_sections = []
    if sources:
        all_sections.extend(source_sections(sources))
    if pilot:
        all_sections.extend(pilot_sections(pilot))

    # Одинаковые сайт, адрес и раздел обрабатываем один раз.
    sections = {}
    for section in all_sections:
        key = (section["site_id"], section["url"], section["section_name"])
        if key in sections and sections[key]["sha256"] != section["sha256"]:
            raise ValueError(f"Разные версии HTML одного раздела: {key}")
        sections[key] = section
    if not sections:
        raise ValueError("Нет согласованных train-разделов")
    return list(sections.values())


def run_signature(sections):
    """Не смешиваем результаты разных версий кода, HTML и манифестов."""
    code = {}
    for name in ("parcel.py", "normalization.py", "html_reader.py", "run_train.py"):
        path = Path(__file__).with_name(name)
        code[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    inputs = {
        "parser_version": VERSION,
        "beautifulsoup4": bs4_version,
        "soupsieve": soupsieve_version,
        "python": sys.version,
        "code": code,
        "sections": sections,
    }
    serialized = json.dumps(inputs, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def process_section(section):
    """Одна секция - одна независимая операция."""
    log = {
        "site_id": section["site_id"],
        "url": section["url"],
        "section_name": section["section_name"],
        "sha256": section["sha256"],
        "status": "error",
        "offers": 0,
        "positions": 0,
    }
    try:
        if section.get("validation_error"):
            raise ValueError(section["validation_error"])
        if not section["locator"]:
            raise ValueError("Не задан локатор раздела")
        content = section["path"].read_bytes()
        if hashlib.sha256(content).hexdigest() != section["sha256"]:
            raise ValueError(f"SHA-256 не совпадает: {section['path']}")
        rows = parse_html(
            content, section["site_id"], "train", section["url"], section["section_name"],
            locator=section["locator"],
            explicit_note=section.get("explicit_note", ""),
            collected_at=section.get("collected_at", ""),
        )
        if not rows:
            raise ValueError("В согласованном разделе не найдено предложений")
    except Exception as error:
        # Ошибка страницы не отменяет остальные. Ctrl+C сюда не попадает.
        log["error"] = f"{type(error).__name__}: {error}"
        return {"rows": [], "log": log}

    positions = set()
    for row in rows:
        positions.add(row["row_order"])
    log["status"] = "ok"
    log["offers"] = len(rows)
    log["positions"] = len(positions)
    return {"rows": rows, "log": log}


def side_file(output, suffix):
    return output.with_name(output.stem + suffix)


def atomic_json(path, data):
    """Сначала пишем временный файл, затем заменяем готовый целиком."""
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)
        file.write("\n")
        file.flush()
        os.fsync(file.fileno())
    os.replace(temporary, path)


def atomic_csv(path, rows, audit=False):
    temporary = path.with_name(path.name + ".tmp")
    write_csv(rows, temporary, audit=audit)
    with temporary.open("rb+") as file:
        os.fsync(file.fileno())
    os.replace(temporary, path)


def collect_results(state):
    records = []
    log = []
    # Индексы сохраняют исходный порядок даже при повторе ошибочных секций.
    for index in range(state["total_sections"]):
        entry = state["results"].get(str(index))
        if entry is not None:
            records.extend(entry["rows"])
            log.append(entry["log"])
    return records, log


def save_results(output, state):
    # Checkpoint - главный источник истины. CSV всегда можно восстановить из него.
    atomic_json(side_file(output, "_checkpoint.json"), state)
    rows, log = collect_results(state)
    atomic_csv(output, rows)
    atomic_csv(side_file(output, "_audit.csv"), rows, audit=True)
    errors = sum(entry["status"] == "error" for entry in log)
    report = {
        "parser_version": VERSION,
        "split": "train",
        "signature": state["signature"],
        "total_sections": state["total_sections"],
        "completed_sections": len(log) - errors,
        "failed_sections": errors,
        "pending_sections": state["total_sections"] - len(log),
        "offers": len(rows),
        "sections": log,
    }
    atomic_json(side_file(output, "_run.json"), report)


def run(sources=None, pilot=None, output=None, resume=False, restart=False):
    sections = collect_sections(sources, pilot)
    signature = run_signature(sections)
    state = {
        "parser_version": VERSION,
        "signature": signature,
        "total_sections": len(sections),
        "results": {},
    }
    if resume and restart:
        raise ValueError("Выберите --resume или --restart")
    if (resume or restart) and output is None:
        raise ValueError("Для восстановления нужен выходной файл")
    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        checkpoint = side_file(output, "_checkpoint.json")
        if resume:
            state = json.loads(checkpoint.read_text(encoding="utf-8"))
            if state["signature"] != signature or state["total_sections"] != len(sections):
                raise ValueError("Изменились входные данные или код. Требуется --restart")
        elif checkpoint.exists() and not restart:
            raise ValueError("Checkpoint уже есть. Используйте --resume или --restart")
        # При восстановлении обновляем CSV, даже если прошлый процесс
        # остановился между сохранением checkpoint и сохранением CSV.
        save_results(output, state)

    for index, section in enumerate(sections):
        key = str(index)
        previous = state["results"].get(key)
        if previous and previous["log"]["status"] == "ok":
            continue
        entry = process_section(section)
        state["results"][key] = entry
        if output is not None:
            save_results(output, state)
            log = entry["log"]
            message = log.get("error", str(log["offers"]) + " предложений")
            print(f"[{index + 1}/{len(sections)}] {log['site_id']}: {log['status']} - {message}", flush=True)

    return collect_results(state)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", type=Path)
    parser.add_argument("--pilot", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--resume", action="store_true", help="Продолжить незавершённый запуск")
    mode.add_argument("--restart", action="store_true", help="Начать заново, заменив checkpoint")
    args = parser.parse_args()

    try:
        rows, log = run(args.sources, args.pilot, args.output, args.resume, args.restart)
    except KeyboardInterrupt:
        parser.exit(130, "\nОстановлено. Для продолжения используйте --resume.\n")
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"Ошибка: {error}\n")

    errors = sum(entry["status"] == "error" for entry in log)
    print(f"{len(log) - errors}/{len(log)} train-разделов, {len(rows)} предложений, ошибок: {errors}")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())

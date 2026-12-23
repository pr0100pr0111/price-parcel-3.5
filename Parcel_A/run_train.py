import argparse
import csv
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

from bs4 import __version__ as bs4_version
from soupsieve import __version__ as soupsieve_version

if __package__:
    from .parcel import VERSION, write_csv, CONTRACT, EXTRA
    from .adapter import parse_section
else:
    from parcel import VERSION, write_csv, CONTRACT, EXTRA
    from adapter import parse_section


def sha256_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_sections(sources, split="train", root=None):
    """Читаем универсальный манифест, сохраняя его порядок и границы."""
    if split not in ("train", "holdout", "all"):
        raise ValueError("Неверный split")
    sources = Path(sources).resolve()
    root = Path(root).resolve() if root is not None else sources.parent.parent
    sections = []
    seen = set()
    with sources.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        required = {"archive_path", "url", "site_id", "split", "sha256",
                    "section_name", "section_locator"}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError("В манифесте отсутствуют обязательные колонки")

        for row in reader:
            if row["split"] not in ("train", "holdout"):
                if row["split"] == "unassigned":
                    continue
                raise ValueError(f"Неизвестный split: {row['split']}")
            if split != "all" and row["split"] != split:
                continue

            if row.get("section_status") in ("draft", "unassigned"):
                continue
            key = (row["site_id"], row["split"], row["url"], row["section_name"])
            if key in seen:
                raise ValueError(f"Повтор раздела в манифесте: {key}")
            seen.add(key)

            error = ""
            locator = None
            expected = row["sha256"].lower()
            relative = Path(row["archive_path"])
            path = (root / relative).resolve()
            if relative.is_absolute() or not path.is_relative_to(root):
                error = "archive_path должен находиться внутри корня архива"
            elif not row["archive_path"] or len(expected) != 64 or any(
                    c not in "0123456789abcdef" for c in expected):
                error = "Нет корректного архива или SHA-256"
            elif row.get("status") and row["status"] != "downloaded":
                error = "Раздел не скачан"
            else:
                try:
                    locator = json.loads(row["section_locator"])
                    if not isinstance(locator, (dict, str)) or not locator:
                        raise ValueError("Пустой или неверный локатор")
                except (TypeError, ValueError) as exc:
                    error = f"Ошибка локатора: {exc}"

            sections.append({
                "site_id": row["site_id"],
                "split": row["split"],
                "url": row["url"],
                "section_name": row["section_name"],
                "path": path,
                "sha256": expected,
                "locator": locator,
                "explicit_note": row.get("explicit_note") or row.get("footnote", ""),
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
            "split": "train",
            "url": spec["url"],
            "section_name": section["section_name"],
            "path": root / spec["archive_path"],
            "sha256": spec["source_sha256"],
            "locator": section["section_locator"],
            "explicit_note": section.get("footnote", ""),
        })
    return sections


def collect_sections(sources, pilot, split="train", root=None):
    all_sections = []
    if sources:
        all_sections.extend(source_sections(sources, split, root))
    if pilot and split == "holdout":
        raise ValueError("Пилот относится только к train")
    if pilot:
        all_sections.extend(pilot_sections(pilot))


    sections = {}
    for section in all_sections:
        key = (section["site_id"], section["split"], section["url"], section["section_name"])
        if key in sections and sections[key]["sha256"] != section["sha256"]:
            raise ValueError(f"Разные версии HTML одного раздела: {key}")
        sections[key] = section
    if not sections:
        raise ValueError("Нет согласованных разделов")
    return list(sections.values())


def code_hashes():
    return {name: sha256_file(Path(__file__).with_name(name))
            for name in ("parcel.py", "normalization.py", "html_reader.py",
                         "adapter.py", "run_train.py", "patterns.json")}


def run_signature(sections, split, sources, pilot):
    """Не смешиваем результаты разных версий кода, HTML и манифестов."""
    inputs = {
        "parser_version": VERSION,
        "beautifulsoup4": bs4_version,
        "soupsieve": soupsieve_version,
        "python": sys.version,
        "code": code_hashes(),
        "split": split,
        "sources_sha256": sha256_file(sources) if sources else None,
        "pilot_sha256": sha256_file(pilot) if pilot else None,
        "sections": sections,
    }
    serialized = json.dumps(inputs, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def checked_html(section):
    if section.get("validation_error"):
        raise ValueError(section["validation_error"])
    content = section["path"].read_bytes()
    if hashlib.sha256(content).hexdigest() != section["sha256"]:
        raise ValueError(f"SHA-256 не совпадает: {section['path']}")
    return content


def process_section(section):
    """Одна секция - одна независимая операция."""
    log = {
        "site_id": section["site_id"],
        "split": section["split"],
        "url": section["url"],
        "section_name": section["section_name"],
        "sha256": section["sha256"],
        "status": "error",
        "offers": 0,
        "positions": 0,
    }
    try:
        content = checked_html(section)
        rows = parse_section(
            content, section["site_id"], section["split"], section["url"], section["section_name"],
            locator=section["locator"],
            explicit_note=section.get("explicit_note", ""),
            collected_at=section.get("collected_at", ""),
        )
        if not rows:
            raise ValueError("В согласованном разделе не найдено предложений")
    except Exception as error:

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


def checkpoint_sections(checkpoint):
    return checkpoint.with_name(checkpoint.stem + "_sections")


def read_checkpoint(checkpoint):
    state = json.loads(checkpoint.read_text(encoding="utf-8"))
    directory = checkpoint_sections(checkpoint)
    if directory.exists():
        for path in directory.glob("*.json"):
            index = int(path.stem)
            if not 0 <= index < state["total_sections"]:
                raise ValueError("Некорректный номер раздела в контрольной точке")
            state["results"][str(index)] = json.loads(path.read_text(encoding="utf-8"))
    return state


def collect_results(state):
    records = []
    log = []

    for index in range(state["total_sections"]):
        entry = state["results"].get(str(index))
        if entry is not None:
            records.extend(entry["rows"])
            log.append(entry["log"])
    return records, log


def save_results(output, state):

    atomic_json(side_file(output, "_checkpoint.json"), state)
    rows, log = collect_results(state)
    atomic_csv(output, rows)
    atomic_csv(side_file(output, "_audit.csv"), rows, audit=True)
    errors = sum(entry["status"] == "error" for entry in log)
    report = {
        "parser_version": VERSION,
        "split": state["split"],
        "code_sha256": code_hashes(),
        "signature": state["signature"],
        "total_sections": state["total_sections"],
        "completed_sections": len(log) - errors,
        "failed_sections": errors,
        "pending_sections": state["total_sections"] - len(log),
        "offers": len(rows),
        "sections": log,
    }
    atomic_json(side_file(output, "_run.json"), report)


def run(sources=None, pilot=None, output=None, resume=False, restart=False,
        split="train", root=None):
    sections = collect_sections(sources, pilot, split, root)
    signature = run_signature(sections, split, sources, pilot)
    state = {
        "parser_version": VERSION,
        "signature": signature,
        "split": split,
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
            state = read_checkpoint(checkpoint)
            if state["signature"] != signature or state["total_sections"] != len(sections):
                raise ValueError("Изменились входные данные или код. Требуется --restart")


            for index, section in enumerate(sections):
                previous = state["results"].get(str(index))
                if previous and previous["log"]["status"] == "ok":
                    try:
                        checked_html(section)
                    except (OSError, ValueError) as error:
                        raise ValueError(f"Сохранённый HTML изменился. Требуется --restart: {error}") from error
        elif checkpoint.exists() and not restart:
            raise ValueError("Checkpoint уже есть. Используйте --resume или --restart")
        else:
            directory = checkpoint_sections(checkpoint)
            if directory.exists():
                shutil.rmtree(directory)

        save_results(output, state)
        checkpoint_sections(checkpoint).mkdir(parents=True, exist_ok=True)

    for index, section in enumerate(sections):
        key = str(index)
        previous = state["results"].get(key)
        if previous and previous["log"]["status"] == "ok":
            continue
        entry = process_section(section)
        state["results"][key] = entry
        if output is not None:
            atomic_json(checkpoint_sections(checkpoint) / f"{index}.json", entry)
            for path, fields in ((output, CONTRACT), (side_file(output, "_audit.csv"), CONTRACT + EXTRA)):
                with path.open("a", encoding="utf-8", newline="") as stream:
                    writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
                    for record in entry["rows"]:
                        row = record.copy()
                        row["warnings"] = ";".join(row.get("warnings", []))
                        writer.writerow(row)
                    stream.flush()
                    os.fsync(stream.fileno())
            log = entry["log"]
            message = log.get("error", str(log["offers"]) + " предложений")
            print(f"[{index + 1}/{len(sections)}] {log['site_id']}: {log['status']} - {message}", flush=True)

    if output is not None:
        save_results(output, state)
    return collect_results(state)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", type=Path)
    parser.add_argument("--pilot", type=Path)
    parser.add_argument("--split", choices=("train", "holdout", "all"), default="train")
    parser.add_argument("--root", type=Path, help="Корень распакованного архива")
    parser.add_argument("--output", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--resume", action="store_true", help="Продолжить незавершённый запуск")
    mode.add_argument("--restart", action="store_true", help="Начать заново, заменив checkpoint")
    args = parser.parse_args()

    try:
        rows, log = run(args.sources, args.pilot, args.output, args.resume, args.restart, args.split, args.root)
    except KeyboardInterrupt:
        parser.exit(130, "\nОстановлено. Для продолжения используйте --resume.\n")
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"Ошибка: {error}\n")

    errors = sum(entry["status"] == "error" for entry in log)
    print(f"{len(log) - errors}/{len(log)} разделов ({args.split}), {len(rows)} предложений, ошибок: {errors}")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())

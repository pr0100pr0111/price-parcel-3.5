"""Выгрузка A строго для train; источники - замороженные секции сборщика и пилота."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

if __package__:
    from .parcel import VERSION, parse_html, write_csv
else:
    from parcel import VERSION, parse_html, write_csv


def source_sections(sources):
    root = sources.resolve().parent.parent
    with sources.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {"archive_path", "url", "site_id", "split", "status", "sha256",
                    "section_name", "section_locator", "section_status"}
        if not required.issubset(reader.fieldnames or ()):
            raise ValueError("Манифест не содержит согласованных разделов")
        for row in reader:
            if row["split"] != "train" or row["section_status"] != "frozen_v1":
                continue
            if row["status"] != "downloaded":
                raise ValueError(f"Замороженный train-раздел не скачан: {row['site_id']}")
            if not row["archive_path"] or not row["sha256"]:
                raise ValueError(f"Нет архива или SHA-256: {row['site_id']}")
            yield dict(site_id=row["site_id"], url=row["url"], section_name=row["section_name"],
                       path=root / row["archive_path"], sha256=row["sha256"],
                       locator=json.loads(row["section_locator"]), collected_at=row.get("collected_at", ""))


def pilot_sections(manifest):
    spec = json.loads(manifest.read_text(encoding="utf-8"))
    root = manifest.resolve().parent.parent.parent
    if spec.get("split", "train") != "train":
        raise ValueError("Пилот должен принадлежать train")
    for section in spec["sections"]:
        yield dict(site_id=spec["site_id"], url=spec["url"], section_name=section["section_name"],
                   path=root / spec["archive_path"], sha256=spec["source_sha256"],
                   locator=section["section_locator"], explicit_note=section.get("footnote", ""))


def run(sources=None, pilot=None):
    sections = {}
    for source in (source_sections(sources) if sources else (), pilot_sections(pilot) if pilot else ()):
        for section in source:
            key = (section["site_id"], section["url"], section["section_name"])
            previous = sections.get(key)
            if previous:
                if previous["sha256"] != section["sha256"]:
                    raise ValueError(f"Разные версии HTML одного раздела: {key}")
                # Пилотный локатор содержит явно утверждённую сноску;
                # совпадающий раздел не запускается дважды.
            sections[key] = section
    if not sections:
        raise ValueError("Нет согласованных train-разделов")
    records, log = [], []
    for section in sections.values():
        content = section["path"].read_bytes()
        digest = hashlib.sha256(content).hexdigest()
        if digest != section["sha256"]:
            raise ValueError(f"SHA-256 не совпадает: {section['path']}")
        rows = parse_html(content, section["site_id"], "train", section["url"], section["section_name"],
                          locator=section["locator"], explicit_note=section.get("explicit_note", ""),
                          collected_at=section.get("collected_at", ""))
        records.extend(rows)
        log.append(dict(site_id=section["site_id"], url=section["url"],
                        section_name=section["section_name"], sha256=digest,
                        offers=len(rows), positions=len({r["row_order"] for r in rows})))
    return records, log


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--sources", type=Path)
    cli.add_argument("--pilot", type=Path)
    cli.add_argument("--output", type=Path, required=True)
    args = cli.parse_args()
    try:
        rows, log = run(args.sources, args.pilot)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        write_csv(rows, args.output)
        write_csv(rows, args.output.with_name(args.output.stem + "_audit.csv"), audit=True)
        args.output.with_name(args.output.stem + "_run.json").write_text(
            json.dumps({"parser_version": VERSION, "split": "train", "sections": log},
                       ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"{len(log)} train-разделов, {len(rows)} предложений: {args.output}")
    except (OSError, ValueError) as error:
        cli.exit(1, f"Ошибка: {error}\n")


if __name__ == "__main__":
    main()

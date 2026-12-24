"""Адаптер закреплённых манифестов FINAL-INPUTS-1 и внешнего снимка A."""

import csv
import importlib
import json
import re
import sys
import types
from pathlib import Path


KNOWN_SPLITS = {"train", "holdout"}
SHA256 = re.compile(r"[0-9a-f]{64}")
A_PACKAGE = "_final_inputs_snapshot_a"


def load_pages(sources, archive_root, split, limit=None):
    columns = {"archive_path", "url", "site_id", "split", "section_name", "section_locator", "sha256"}
    pages = []
    keys = set()
    with sources.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not columns.issubset(reader.fieldnames or ()):
            raise ValueError(f"{sources}: не хватает колонок манифеста")
        for row in reader:
            if not all(row.get(column) for column in columns):
                raise ValueError(f"{sources}:{reader.line_num}: пустое обязательное поле")
            if row["split"] not in KNOWN_SPLITS or not SHA256.fullmatch(row["sha256"]):
                raise ValueError(f"{sources}:{reader.line_num}: некорректный split или SHA-256")
            if split != "all" and row["split"] != split:
                continue
            archive_path = Path(row["archive_path"])
            if archive_path.is_absolute() or ".." in archive_path.parts:
                raise ValueError(f"{sources}:{reader.line_num}: путь должен быть внутри архива")
            locator = json.loads(row["section_locator"])
            if not isinstance(locator, dict) or not locator.get("root"):
                raise ValueError(f"{sources}:{reader.line_num}: некорректный локатор")
            key = row["site_id"], row["url"], row["section_name"]
            if key in keys:
                raise ValueError(f"{sources}:{reader.line_num}: повтор раздела {key}")
            keys.add(key)
            pages.append((
                archive_root / archive_path, row["url"], row["site_id"], row["split"],
                row["section_name"], locator, row.get("footnote") or "", row["sha256"],
            ))
            if limit is not None and len(pages) == limit:
                break
    if not pages or (limit is not None and len(pages) != limit):
        raise ValueError(f"{sources}: недостаточно разделов для запуска")
    return pages


def snapshot_dir(snapshot):
    current = snapshot / "parsers/parser_a"
    return current if current.is_dir() else snapshot / "Parcel_A"


def external_a(snapshot):
    package_dir = snapshot_dir(snapshot)
    module = types.ModuleType(A_PACKAGE)
    module.__path__ = [str(package_dir)]
    sys.modules[A_PACKAGE] = module
    return importlib.import_module(f"{A_PACKAGE}.parcel")

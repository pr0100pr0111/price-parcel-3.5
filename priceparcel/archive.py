"""One fixed input archive, including common section boundaries, for both methods."""
from .evaluation import write_csv as write_csv

import csv
import hashlib
import json
from pathlib import Path
from bs4 import BeautifulSoup

PREFIX = "site_id split url section_name row_order".split()
COLS = PREFIX + "service_name price_type amount amount_max currency unit condition raw_text".split()
PRED, GOLD = COLS + ["parser_version"], COLS + ["labeled_by"]
CONFIG = Path("config/dataset.json")


def digest(b):
    return hashlib.sha256(b).hexdigest()


def pages():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    sites = config["sites"]
    split = {s["site_id"]: s["split"] for s in sites}
    if (
        len(split) != 20
        or list(split.values()).count("train") != 14
        or list(split.values()).count("holdout") != 6
    ):
        raise ValueError("Ожидается 14 train и 6 holdout")
    owners = {}
    for s in sites:
        if owners.setdefault(s["owner_group"], s["split"]) != s["split"]:
            raise ValueError("Связанные домены попали в разные выборки")
    for key in ("page_id", "url", "archive_path", "sha256"):
        if len(set(p[key] for p in config["pages"])) != len(config["pages"]):
            raise ValueError("Дубль " + key)
    for p in config["pages"]:
        if p["split"] != split[p["site_id"]]:
            raise ValueError("Несогласованный split")
    return config["pages"]


def txt(node):
    return " ".join(node.get_text(" ", strip=True).split()) if node else ""


def section(p):
    data = Path(p["archive_path"]).read_bytes()
    if digest(data) != p["sha256"]:
        raise ValueError("HTML изменился: " + p["page_id"])
    soup = BeautifulSoup(data.decode(p["encoding"]), "html.parser")
    loc = p["locator"]
    container = soup.select(loc["root"])[loc["index"]]
    nodes = container.select(loc["rows"])[loc["start"] : loc["end"]]
    if len(nodes) != p["rows"] or not nodes:
        raise ValueError("Проверьте границы " + p["page_id"])
    return container, nodes


def raw(node):
    cells = node.find_all(["td", "th"], recursive=False)
    return " | ".join(txt(c) for c in cells).strip(" |") if cells else txt(node)


def location(p, i):
    return {**{k: p[k] for k in PREFIX[:-1]}, "row_order": str(i)}


def read(path, fields=None):
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if fields is not None and reader.fieldnames != fields:
            raise ValueError(f"{path}: неверная схема CSV")
        rows = list(reader)
        if any(None in r or None in r.values() for r in rows):
            raise ValueError(f"{path}: нарушено число столбцов")
        return rows

"""Извлекает HTML-прайс и сохраняет predictions_b.csv по командному стандарту."""

import argparse
import csv
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

from bs4 import BeautifulSoup
from soupsieve import SelectorSyntaxError

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from parsers.parser_b.normalization import NUMBER, clean_text, find_prices, normalize_price


PARSER_VERSION = "1.2.1"
FIELDS = (
    "site_id", "split", "url", "section_name", "row_order", "service_name",
    "price_type", "amount", "amount_max", "currency", "unit", "condition",
    "raw_text", "parser_version",
)
HEADINGS = ("h1", "h2", "h3", "h4", "h5", "h6")
MISSING = {"", "-", "–", "—", "по запросу", "по согласованию", "уточняйте"}
MARKER = re.compile(r"\*+")
PRICE_HEADER = re.compile(r"^(?:стоимость|цена)\b", re.I)
CONDITION_HEADER = re.compile(r"^(?:услови[ея]|примечани[ея])\b", re.I)
HEADER_LABELS = {"услуга", "наименование", "наименование услуги", "вид работ"}
VARIANT_NUMBER = rf"(?:{NUMBER})"
SLASH = re.compile(
    rf"(?P<amounts>{VARIANT_NUMBER}(?:\s*/\s*{VARIANT_NUMBER})+)"
    r"\s*(?:₽|р\.?|руб\.?|RUB)?\s*(?:\((?P<labels>.+)\))?",
    re.I,
)
CONDITION_START = re.compile(r"^(?:при|без|с|только|для|если|за|бесплатно)\b", re.I)
NOTE_SELECTOR = ".scr3_table_descr p, .footnote, .price-footnote, [data-footnote]"

BLOCK_FIELDS = {
    "repairmobile": ("h3", ".price-amount b", ".price-amount span"),
    "dilaxy": (".dcat-work-name strong", ".dcat-work-cost b", ".dcat-labor-label"),
    "rabit": ("a", "p", None),
    "astraservice": (".table__link", ":scope > .table__td:nth-child(4)", None),
    "quantumservice": (":scope > strong, :scope > span", "[data-price-value]",
                       "[data-price-note], :scope > small"),
}


def visible_text(node):
    if node is None:
        return ""
    return clean_text(" ".join(
        text for text in node.strings
        if not any(parent.name in {"s", "del", "strike"} for parent in text.parents)
    ))


def raw_text(node):
    return clean_text(node.get_text(" ", strip=True))


def own_rows(root, selector):
    for row in root.select(selector):
        if root.name != "table" or row.find_parent("table") is root:
            yield row


def direct_cells(row):

    return row.find_all(("td", "th"), recursive=False)


def table_columns(root):
    header = next((
        direct_cells(row) for row in own_rows(root, "tr")
        if direct_cells(row) and (
            row.find_parent("thead") or all(cell.name == "th" for cell in direct_cells(row))
            or visible_text(direct_cells(row)[0]).casefold() in HEADER_LABELS
        )
    ), [])
    headers = [visible_text(cell) for cell in header]
    price = next((i for i, name in enumerate(headers) if PRICE_HEADER.match(name)), 1)
    condition = next((i for i, name in enumerate(headers) if CONDITION_HEADER.match(name)), None)
    return price, condition


def table_fields(row, columns):
    cells = direct_cells(row)
    if not cells or all(cell.name == "th" for cell in cells) or row.find_parent("thead"):
        return None
    price_index, condition_index = columns
    name = visible_text(cells[0])
    price = visible_text(cells[price_index]) if len(cells) > price_index else ""
    if not name or (name.casefold() in HEADER_LABELS and PRICE_HEADER.match(price)):
        return None

    if len(cells) == 1 and cells[0].has_attr("colspan"):
        return None
    condition = visible_text(cells[condition_index]) if condition_index is not None and (
        len(cells) > condition_index
    ) else ""
    original = " | ".join(raw_text(cell) for cell in cells if raw_text(cell))
    return name, price, condition, original


def block_fields(row, site_id):
    if site_id not in BLOCK_FIELDS:
        raise ValueError(f"{site_id}: нет правил для структуры блока {row.name}")
    name_selector, price_selector, note_selector = BLOCK_FIELDS[site_id]
    name_node, price_node = row.select_one(name_selector), row.select_one(price_selector)
    if name_node is None:
        return None
    if site_id == "quantumservice":
        service = row.select_one(":scope > span")
        name = " ".join((visible_text(name_node), clean_text(" ".join(
            str(text) for text in service.find_all(string=True, recursive=False)
        ))))
    else:
        name = visible_text(name_node)
    notes = row.select(note_selector) if note_selector else []
    condition = "; ".join(visible_text(note) for note in notes if visible_text(note))
    return name, visible_text(price_node), condition, raw_text(row)


def section_notes(root, explicit_note=""):
    notes = [explicit_note] if explicit_note else [
        raw_text(cell) for cell in root.select("tfoot td")
    ]
    if not explicit_note:
        for scope in (root, *root.parents):
            matches = scope.select(NOTE_SELECTOR)
            if matches:
                notes.extend(raw_text(note) for note in matches)
                break
            if len(scope.select("table")) > 2:
                break
    return list(dict.fromkeys(note for note in notes if note))


def attached_notes(notes, *texts):
    markers = {match.group() for text in texts for match in MARKER.finditer(text)}
    for note in notes:
        marker = MARKER.match(note)
        if marker and marker.group() not in markers:
            continue
        condition = note[marker.end():].strip() if marker else note
        if condition.casefold().rstrip(".") == "указана стоимость работ без стоимости запчасти":
            condition = "Без стоимости запчасти"
        if condition:
            yield note, condition


def join_conditions(*parts):
    return "; ".join(dict.fromkeys(part for part in parts if part))


def normalize_cell(price, condition):
    if price.casefold() in MISSING:
        result = normalize_price(None)
        result["condition"] = join_conditions(price, condition)
        return result


    matches = find_prices(price, default_currency="RUB", bare=True)
    if not matches or matches[0].start() != 0:
        return None
    match = matches[0]
    suffix = price[match.end():].strip(" ,;.")
    if suffix:
        description = suffix.removeprefix("(").removesuffix(")").strip()
        if not (description.startswith("/") or CONDITION_START.match(description)):
            return None
        suffix = description
    result = normalize_price(match, join_conditions(suffix, condition), default_currency="RUB")
    if result["currency"] not in {"", "RUB"} or any(
        flag in result["warnings"] for flag in ("mixed_currency", "negative_amount", "reversed_range")
    ):
        return None
    return result


def variants(price):
    match = SLASH.fullmatch(price)
    if not match:
        yield "", "", price
        return
    amounts = [part.strip() for part in match["amounts"].split("/")]
    labels = [part.strip() for part in (match["labels"] or "").split("/")]
    if len(labels) != len(amounts) or not all(labels) or len(set(labels)) != len(labels):
        labels = [""] * len(amounts)
    for position, (amount, label) in enumerate(zip(amounts, labels), 1):
        yield label or f"вариант {position}", label, amount


def parse_prices(html, url, *, site_id, split, section_name="", fallback_section="",
                 locator=None, footnote=""):
    soup = BeautifulSoup(html, "html.parser")
    if locator:
        spec = {"root": locator} if isinstance(locator, str) else locator
        roots = soup.select(spec["root"])
        index = spec.get("index", 0)
        if not 0 <= index < len(roots):
            raise ValueError(f"{url}: локатор {spec['root']!r} [{index}] ничего не нашёл")
        roots = [roots[index]]
    else:
        spec = {}
        roots = soup.find_all("table")

    positions = Counter()
    for root in roots:
        heading = root.find_previous(HEADINGS)
        section = section_name or (visible_text(heading) if heading else "") or fallback_section
        notes = section_notes(root, footnote)
        selector = spec.get("rows", "tr")
        rows = list(own_rows(root, selector))[spec.get("start", 0):spec.get("end")]
        columns = table_columns(root) if root.name == "table" else None
        for row in rows:
            if row.find_parent("tfoot"):
                continue
            fields = table_fields(row, columns) if columns else block_fields(row, site_id)
            if fields is None:
                continue
            if not section:
                raise ValueError(f"{url}: у таблицы нет заголовка, укажите section_name")
            positions[section] += 1
            name, price, condition, original = fields
            for note, note_condition in attached_notes(notes, name, price):
                original += " | " + note
                condition = join_conditions(condition, note_condition)
            name = MARKER.sub("", name).strip()
            conditional = re.compile(r"\(\s*(?:бесплатно\s+при ремонте|в случае ремонта\s+бесплатно|при ремонте\s+бесплатно)\s*\)", re.I)
            if conditional.search(name) or conditional.search(price):
                name = conditional.sub("", name).strip()
                price = conditional.sub("", price).strip()
                paid = normalize_cell(price, join_conditions(condition, "без ремонта"))
                if paid and paid["price_type"] not in ("free", "cond_free", "missing"):
                    free = normalize_price(find_prices("бесплатно при ремонте")[0], condition, default_currency="RUB")
                    free["price_type"] = "cond_free"
                    free["condition"] = join_conditions(condition, "при ремонте")
                    for label, offer in (("при ремонте", free), ("без ремонта", paid)):
                        yield (site_id, split, url, section, positions[section], f"{name} ({label})", offer["price_type"], offer["amount"], offer["amount_max"], offer["currency"], offer["unit"], offer["condition"], original, PARSER_VERSION)
                    continue
            for label, variant_condition, amount_text in variants(MARKER.sub("", price)):
                offer = normalize_cell(amount_text, join_conditions(condition, variant_condition))
                if offer is None:
                    continue
                service = f"{name} ({label})" if label else name
                yield (
                    site_id, split, url, section, positions[section], service, offer["price_type"],
                    offer["amount"], offer["amount_max"], offer["currency"], offer["unit"],
                    offer["condition"], original, PARSER_VERSION,
                )


def collector_pages(sources_file, split):
    archive_root = sources_file.resolve().parent.parent
    with sources_file.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {"archive_path", "url", "site_id", "split", "status",
                    "section_name", "section_locator", "section_status"}
        if not required.issubset(reader.fieldnames or ()):
            raise ValueError("CSV сборщика не содержит согласованных разделов")
        for row in reader:
            if row["split"] != split or row["section_status"] != "frozen_v1":
                continue
            if row["status"] != "downloaded":
                print(f'{row["site_id"]}: пропуск, статус {row["status"]}', file=sys.stderr)
                continue
            locator = json.loads(row["section_locator"])
            yield (
                archive_root / row["archive_path"], row["url"], row["site_id"], row["split"],
                row["section_name"], locator, "", row.get("sha256") or "",
            )


def pilot_pages(pilot_file):
    pilot = json.loads(pilot_file.read_text(encoding="utf-8"))
    archive_root = pilot_file.resolve().parent.parent.parent
    for section in pilot["sections"]:
        yield (
            archive_root / pilot["archive_path"], pilot["url"], pilot["site_id"], "train",
            section["section_name"], section["section_locator"], section.get("footnote", ""),
            pilot.get("source_sha256", ""),
        )


def archive_pages(args, parser):
    if args.sources or args.pilot or args.manifest:
        if args.html_file or args.url or args.site_id or args.section_name:
            parser.error("архив используется отдельно от аргументов одной страницы")
        if args.sources:
            yield from collector_pages(args.sources, args.split or "train")
        elif args.pilot:
            if args.split and args.split != "train":
                parser.error("--pilot поддерживает только train")
            yield from pilot_pages(args.pilot)
        else:
            with args.manifest.open(encoding="utf-8-sig", newline="") as stream:
                reader = csv.DictReader(stream)
                required = {"html_file", "url", "site_id", "split"}
                if not required.issubset(reader.fieldnames or ()):
                    raise ValueError("CSV архива должен содержать html_file,url,site_id,split")
                for row in reader:
                    if not all((row.get(field) or "").strip() for field in required):
                        raise ValueError(f"CSV архива: пустое поле в строке {reader.line_num}")
                    if row["split"] not in {"train", "holdout"}:
                        raise ValueError(f"CSV архива: неверный split в строке {reader.line_num}")
                    if args.split and row["split"] != args.split:
                        continue
                    yield (
                        args.manifest.parent / row["html_file"], row["url"], row["site_id"],
                        row["split"], row.get("section_name") or "",
                        row.get("section_locator"), row.get("footnote") or "", "",
                    )
    else:
        if not all((args.html_file, args.url, args.site_id, args.split)):
            parser.error("укажите HTML, URL, --site-id и --split либо передайте архив")
        yield args.html_file, args.url, args.site_id, args.split, args.section_name, None, "", ""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("html_file", type=Path, nargs="?")
    parser.add_argument("url", nargs="?")
    parser.add_argument("--site-id")
    parser.add_argument("--split", choices=("train", "holdout"))
    parser.add_argument("--section-name", default="")
    archive = parser.add_mutually_exclusive_group()
    archive.add_argument("--manifest", type=Path, help="CSV со списком сохранённых страниц")
    archive.add_argument("--sources", type=Path, help="data/sources.csv сборщика (по умолчанию train)")
    archive.add_argument("--pilot", type=Path, help="data/pilot/sections_u01.json")
    parser.add_argument("--output", type=Path, default=Path("predictions_b.csv"))
    args = parser.parse_args()
    try:
        rows = []
        sections = 0
        for path, url, site_id, split, section, locator, footnote, sha256 in archive_pages(args, parser):
            html = path.read_bytes()
            if sha256 and hashlib.sha256(html).hexdigest() != sha256:
                raise ValueError(f"{path}: SHA-256 не совпадает с манифестом")
            records = list(parse_prices(
                html, url, site_id=site_id, split=split, section_name=section,
                locator=locator, footnote=footnote,
            ))
            if not records:
                print(f"{site_id}: нет предложений в {section or url}", file=sys.stderr)
            sections += 1
            rows.extend(records)
        if not sections:
            raise ValueError("манифест не содержит подходящих разделов")
        with args.output.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(FIELDS)
            writer.writerows(rows)
        print(f"{sections} разделов, {len(rows)} предложений: {args.output}", file=sys.stderr)
    except (OSError, ValueError, csv.Error, SelectorSyntaxError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()

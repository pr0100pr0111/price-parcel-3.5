"""Извлекает строки HTML-прайса и сохраняет predictions_b.csv в формате v1.0."""

import argparse
import csv
import re
import sys
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path


# Поддержка запуска python3 parser_B/parse_tables.py из любой рабочей папки.
if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from Parcel_A.normalization import clean_text as clean_price_text
from Parcel_A.normalization import find_prices, normalize_price


PARSER_VERSION = "1.1.0"
FIELDS = (
    "site_id", "split", "url", "section_name", "row_order", "service_name",
    "price_type", "amount", "amount_max", "currency", "unit", "condition",
    "raw_text", "parser_version",
)
DASHES = str.maketrans("–—−", "---")
MISSING = {"", "-", "по запросу", "по согласованию", "уточняйте"}
HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
CONDITION_START = re.compile(r"(?:при|без|с|только|для|если|за)\s", re.I)


def clean_text(parts):
    return " ".join("".join(parts).split())


class PriceTable(HTMLParser):
    def __init__(self):
        super().__init__()
        self.table_depth = 0
        self.in_header = False
        self.heading = None
        self.heading_text = []
        self.section = ""
        self.cells = []
        self.cell = None
        self.current_cell = ""
        self.strike_depth = 0
        self.rows = []

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.table_depth += 1
        elif not self.table_depth and tag in HEADINGS:
            self.heading = tag
            self.heading_text = []
        elif self.table_depth == 1:
            if tag == "thead":
                self.in_header = True
            elif tag == "tr":
                self.cells = []
            elif tag in {"td", "th"}:
                self.current_cell = tag
                self.cell = ([], [])
                self.strike_depth = 0
            elif self.cell is not None and tag in {"s", "del", "strike"}:
                self.strike_depth += 1
            elif tag == "br":
                self.handle_data(" ")

    def handle_data(self, data):
        if self.table_depth == 1 and self.cell is not None:
            raw, active = self.cell
            raw.append(data)
            if not self.strike_depth:
                active.append(data)
        elif self.heading is not None:
            self.heading_text.append(data)

    def handle_endtag(self, tag):
        if tag == "table":
            self.table_depth = max(0, self.table_depth - 1)
        elif tag == self.heading:
            self.section = clean_text(self.heading_text)
            self.heading = None
        elif self.table_depth == 1:
            if tag == self.current_cell and self.cell is not None:
                raw, active = self.cell
                self.cells.append((tag, clean_text(raw), clean_text(active)))
                self.cell = None
            elif tag in {"s", "del", "strike"} and self.strike_depth:
                self.strike_depth -= 1
            elif tag == "thead":
                self.in_header = False
            elif tag == "tr" and not self.in_header and self.cells:
                self.rows.append((self.section, self.cells))
                self.cells = []


def normalize_cell(price_text, extra_condition):
    # Общий нормализатор принимает совпадение и текст после него, а здесь
    # цена уже выделена из HTML и может быть записана без символа валюты.
    text = clean_price_text(price_text).translate(DASHES)
    if text.casefold() in MISSING:
        condition = " ".join(filter(None, (price_text, extra_condition)))
        return normalize_price(None, condition) | {"condition": condition, "unit": "услуга"}

    matches = find_prices(text, default_currency="RUB", bare=True)
    if len(matches) != 1 or matches[0].start() != 0:
        return None

    match = matches[0]
    suffix = text[match.end():].strip()
    if suffix and not (suffix.startswith("/") or CONDITION_START.match(suffix)):
        return None

    condition = " ".join(filter(None, (suffix, extra_condition)))
    result = normalize_price(match, condition, default_currency="RUB")
    result["unit"] = result["unit"] or "услуга"
    return result


def parse_prices(html, url, *, site_id, split, section_name="", fallback_section=""):
    table = PriceTable()
    table.feed(html)
    table.close()

    positions = Counter()
    for heading, cells in table.rows:
        if all(tag == "th" for tag, _, _ in cells) or not cells[0][2]:
            continue

        service_name = cells[0][2]
        price_text = cells[1][2] if len(cells) >= 2 else ""
        if service_name.casefold() in {"услуга", "наименование", "наименование услуги", "вид работ"}:
            if price_text.casefold() in {"цена", "цена, руб.", "стоимость", "стоимость, руб."}:
                continue

        section = section_name or heading or fallback_section
        if not section:
            raise ValueError(f"{url}: у таблицы нет заголовка, укажите section_name")

        positions[section] += 1
        if len(cells) > 3 or (len(cells) == 1 and cells[0][0] != "td"):
            continue

        extra_condition = cells[2][2] if len(cells) == 3 else ""
        price = normalize_cell(price_text, extra_condition)
        if price is None:
            continue

        raw_text = " ".join(raw for _, raw, _ in cells if raw)
        yield (
            site_id, split, url, section, positions[section], service_name, price["price_type"],
            price["amount"], price["amount_max"], price["currency"], price["unit"],
            price["condition"], raw_text, PARSER_VERSION,
        )


def collector_pages(sources_file):
    # Сборщик сохраняет archive_path относительно корня репозитория.
    archive_root = sources_file.resolve().parent.parent
    with sources_file.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {"archive_path", "url", "site_id", "split", "status"}
        if not required.issubset(reader.fieldnames or ()):
            raise ValueError("CSV сборщика должен содержать archive_path,url,site_id,split,status")
        for row in reader:
            if row["status"] != "downloaded":
                print(f'{row["site_id"]}: пропуск, статус {row["status"]}', file=sys.stderr)
                continue
            if row["split"] not in {"train", "holdout"} or not all(
                row[field] for field in ("archive_path", "site_id", "url")
            ):
                raise ValueError(f"CSV сборщика: неверные данные в строке {reader.line_num}")
            yield (
                archive_root / row["archive_path"], row["url"], row["site_id"],
                row["split"], row.get("section_name") or "", row.get("title") or "",
            )


def archive_pages(args, parser):
    if args.sources:
        if args.html_file or args.url or args.site_id or args.split or args.section_name:
            parser.error("--sources используется отдельно от аргументов одной страницы")
        yield from collector_pages(args.sources)
    elif args.manifest:
        if args.html_file or args.url or args.site_id or args.split or args.section_name:
            parser.error("--manifest используется отдельно от аргументов одной страницы")
        with args.manifest.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            required = {"html_file", "url", "site_id", "split"}
            if not required.issubset(reader.fieldnames or ()):
                raise ValueError("CSV архива должен содержать html_file,url,site_id,split")
            for row in reader:
                if not all(row.get(field, "").strip() for field in required):
                    raise ValueError(f"CSV архива: пустое поле в строке {reader.line_num}")
                if row["split"] not in {"train", "holdout"}:
                    raise ValueError(f"CSV архива: неверный split в строке {reader.line_num}")
                yield (
                    args.manifest.parent / row["html_file"], row["url"],
                    row["site_id"], row["split"], row.get("section_name") or "", "",
                )
    else:
        if not all((args.html_file, args.url, args.site_id, args.split)):
            parser.error("укажите HTML, URL, --site-id и --split либо передайте --manifest или --sources")
        yield args.html_file, args.url, args.site_id, args.split, args.section_name, ""


def read_html(path):
    data = path.read_bytes()
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        charset = re.search(rb"""charset\s*=\s*["']?([\w-]+)""", data[:8192], re.I)
        if charset is None:
            raise ValueError(f"{path}: не удалось определить кодировку HTML")
        return data.decode(charset[1].decode("ascii"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("html_file", type=Path, nargs="?")
    parser.add_argument("url", nargs="?")
    parser.add_argument("--site-id")
    parser.add_argument("--split", choices=("train", "holdout"))
    parser.add_argument("--section-name", default="", help="имя раздела для файла с одним разделом")
    archive = parser.add_mutually_exclusive_group()
    archive.add_argument("--manifest", type=Path, help="CSV со списком сохранённых страниц")
    archive.add_argument("--sources", type=Path, help="data/sources.csv из архива сборщика")
    parser.add_argument("--output", type=Path, default=Path("predictions_b.csv"))
    args = parser.parse_args()

    try:
        # Проверяем все страницы до открытия итогового файла.
        rows = []
        for path, url, site_id, split, section, fallback in archive_pages(args, parser):
            html = read_html(path)
            rows.extend(parse_prices(
                html, url, site_id=site_id, split=split, section_name=section, fallback_section=fallback,
            ))
        with args.output.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(FIELDS)
            writer.writerows(rows)
    except (OSError, ValueError, LookupError, csv.Error) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()

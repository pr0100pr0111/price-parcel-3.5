"""Первый вариант парсера Б для двухколоночных таблиц прайса."""

import argparse
import csv
import re
import sys
from html.parser import HTMLParser
from pathlib import Path


PRICE = re.compile(r"(от\s+)?([0-9][0-9 ]*)(?:\s*(?:₽|руб\.?))?", re.I)


class PriceTable(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_table = False
        self.cell = None
        self.cells = []
        self.rows = []

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.in_table = True
        elif self.in_table and tag == "tr":
            self.cells = []
        elif self.in_table and tag == "td":
            self.cell = []
        elif tag == "br" and self.cell is not None:
            self.cell.append(" ")

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag == "td" and self.cell is not None:
            self.cells.append(" ".join("".join(self.cell).split()))
            self.cell = None
        elif self.in_table and tag == "tr" and self.cells:
            self.rows.append(self.cells)
            self.cells = []
        elif tag == "table":
            self.in_table = False


def parse_prices(html, url):
    table = PriceTable()
    table.feed(html)
    table.close()

    for row_order, cells in enumerate(table.rows, start=1):
        if len(cells) != 2 or not cells[0]:
            continue

        service_name, price = cells
        match = PRICE.fullmatch(price)
        if match:
            amount = int(match[2].replace(" ", ""))
            price_type = "from" if match[1] else "free" if amount == 0 else "exact"
            currency, condition = "RUB", ""
        elif price.casefold() == "бесплатно":
            amount, price_type, currency, condition = 0, "free", "RUB", ""
        elif price.casefold() in {"", "-", "—", "по согласованию", "уточняйте"}:
            amount, price_type, currency, condition = "", "missing", "", price
        else:
            continue

        yield url, row_order, service_name, price_type, amount, currency, condition


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("html_file", type=Path)
    parser.add_argument("url")
    args = parser.parse_args()
    writer = csv.writer(sys.stdout)
    writer.writerow(
        ["url", "row_order", "service_name", "price_type", "amount", "currency", "condition"]
    )
    writer.writerows(parse_prices(args.html_file.read_text(encoding="utf-8"), args.url))


if __name__ == "__main__":
    main()

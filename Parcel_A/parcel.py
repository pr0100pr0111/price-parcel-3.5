import argparse
import csv
import re
import sys
from pathlib import Path
from urllib.parse import urldefrag, urlsplit

from bs4 import BeautifulSoup, Comment, NavigableString, Tag

if __package__:
    from .normalization import DASHES, DASH_CLASS, CURRENCY, MISSING, clean_text, currency_code, find_prices, normalize_price
else:
    from normalization import DASHES, DASH_CLASS, CURRENCY, MISSING, clean_text, currency_code, find_prices, normalize_price

VERSION = "1.3.1"
# Колонки строго по контракту v1.0 (раздел 2), в его порядке
FIELDS = "site_id split url section_name row_order service_name price_type amount amount_max currency unit condition".split()
CONTRACT = FIELDS + ["raw_text", "parser_version"]
EXTRA = "raw_price warnings method collected_at".split()  # только в *_audit.csv
# Общие границы текстовых блоков, а не селекторы конкретных сайтов
BLOCKS = set("div p li article section main dt dd ul ol table tbody thead tfoot br".split())
SERVICE = re.compile(r"^(?:ремонт|замена|диагностика|настройка|установка|чистка|очистка|восстановление|обслуживание|прошивка|разборка|сборка|пайка|проверка|разблокировка|переклейка|профилактика|дисплей|экран|аккумулятор|батарея|камера|разъ[её]м|динамик|микрофон|кнопка|корпус|стекло)\b", re.I)
NOISE = re.compile(r"^(?:гарантия\b|телефон\s*[:+]|тел\.|контакты\b|адрес\b|режим работы\b|скидка\b|акция\b|итого\b|прайс(?:-лист)?$|цены$|услуги$|наименование(?: услуги)?$|цена(?:[, ]+.*)?$)", re.I)
SECTION = re.compile(r"^(?:ремонт|обслуживание) (?:смартфонов|телефонов|планшетов)(?: и планшетов)?$", re.I)
MODEL = re.compile(r"\b(?:iPhone|iPad|Samsung|Galaxy|Xiaomi|Redmi|POCO|Honor|Huawei|Realme|Pixel|OnePlus)\b", re.I)
VARIANT = re.compile(r"(?:без|с) разборк(?:и|ой)|(?:без|с) запчаст(?:ей|ями)|оригинал(?:ьный)?|аналог|при отказе(?: от ремонта)?|при ремонте", re.I)
FOOTNOTE = re.compile(r"^(?:\*+|\[\d+\])\s*\S")
OLD_CLASS = re.compile(r"(?:^|[-_])(?:old[-_]?price|price[-_]?old|oldprice)(?:$|[-_])", re.I)


SLASH = re.compile(r"^\s*(\d[\d ]*)\*?((?:\s*/\s*\d[\d ]*\*?)+)\s*(?:р\.?|руб\.?|₽)\s*(?:\((.+)\))?\s*$", re.I)


def expand_slash(cell):
    """"500/700 р. (а/б)" -> [("а", "500 р."), ("б", "700 р.")]; без подписей - "вариант 1/2"."""
    m = SLASH.match(cell)
    if not m:
        return None
    nums = [m.group(1).strip()] + [x.strip(" *") for x in m.group(2).split("/") if x.strip(" *")]
    labels = [x.strip() for x in (m.group(3) or "").split("/")]
    if len(labels) != len(nums) or not all(labels):
        labels = [f"вариант {i}" for i in range(1, len(nums) + 1)]
    return [(label, f"{num} р.") for label, num in zip(labels, nums)]


def is_old_price(tag):
    style = tag.get("style", "").lower()
    return (tag.name in ("s", "strike", "del") or "line-through" in style
            or any(OLD_CLASS.search(c) for c in tag.get("class", [])))


def join_text(parts):
    result = []
    for part in parts:
        if not part:
            continue
        if result and result[-1][-1].isalpha() and part[0].isdigit():
            result.append(" ")
        result.append(part)
    return "".join(result)


def text_pair(node):
    if isinstance(node, Comment):
        return "", ""
    if isinstance(node, NavigableString):
        return str(node), str(node)
    if not isinstance(node, Tag):
        return "", ""
    if node.name == "br":
        return " ", " "
    pairs = [text_pair(child) for child in node.children]
    raw = join_text(p[0] for p in pairs)
    active = join_text(p[1] for p in pairs)
    return raw, "" if is_old_price(node) else active


def extract_rows(html, section_selector=None):
    if isinstance(html, bytes):
        try:
            html = html.decode("utf-8-sig")
        except UnicodeDecodeError:
            pass
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.select("head, script, style, template, noscript, [hidden], [aria-hidden=true]"):
        if tag.parent is not None:
            tag.decompose()
    roots = soup.select(section_selector) if section_selector else [soup.body or soup]
    if section_selector and len(roots) != 1:
        raise ValueError("Section selector must match exactly one element")
    rows = []
    buffer = []

    def flush():
        raw = clean_text(join_text(p[0] for p in buffer))
        active = clean_text(join_text(p[1] for p in buffer))
        if raw:
            rows.append(("text", raw, [active]))
        buffer.clear()

    def walk(node):
        if isinstance(node, Comment):
            return
        if isinstance(node, NavigableString):
            buffer.append((str(node), str(node)))
            return
        if not isinstance(node, Tag):
            return
        if node.name == "table":
            flush()
            rows.append(("table_boundary", "", []))
            for child in node.children:
                walk(child)
            flush()
            rows.append(("table_boundary", "", []))
            return
        if node.name == "tr":
            flush()
            cells = node.find_all(["td", "th"], recursive=False)
            pairs = [text_pair(cell) for cell in cells]
            if pairs:
                kind = "header" if all(c.name == "th" for c in cells) else "row"
                rows.append((kind, " | ".join(clean_text(p[0]) for p in pairs), [clean_text(p[1]) for p in pairs]))
            # в реальном HTML <tr> бывает не закрыт - следующие строки оказываются вложенными
            for child in node.children:
                if isinstance(child, Tag) and child.name == "tr":
                    walk(child)
            return
        if re.fullmatch(r"h[1-6]", node.name or ""):
            flush()
            raw, active = text_pair(node)
            rows.append(("heading", clean_text(raw), [clean_text(active)]))
            return
        if is_old_price(node):
            buffer.append(text_pair(node))
            return
        if node.name in BLOCKS:
            flush()
            for child in node.children:
                walk(child)
            flush()
        elif any(isinstance(c, Tag) and (c.name in BLOCKS or c.name == "tr") for c in node.children):
            for child in node.children:
                walk(child)
        else:
            buffer.append(text_pair(node))

    for root in roots:
        walk(root)
        flush()
    return rows


def clean_name(text):
    return clean_text(text).strip(" :;|" + DASHES + "/,.")


def text_prices(text, default_currency="", bare=False):
    text = clean_text(text)
    for separator in re.finditer(rf"\s+{DASH_CLASS}\s+|:\s+", text):
        left, right = text[:separator.start()], text[separator.end():]
        if re.search(r"(?<![\w.])\d{3,}(?: \d{3})*\s*$", left) and re.match(r"\d", right) and not MODEL.search(left[-25:]):
            continue  # "1500 - 3000 ₽": диапазон, а не "название - цена" ("iPhone 15 - 3000 ₽" остаётся названием)
        if left and not find_prices(left):
            matches = find_prices(right, default_currency, bare)
            if matches and matches[0].start() == 0:
                return clean_name(left), right, matches
    matches = find_prices(text, default_currency, bare)
    name = clean_name(text[:matches[0].start()]) if matches else clean_name(text)
    return name, text, matches


def make_offers(name, text, matches, currency=""):
    if not matches:
        return [(name, "", normalize_price(None))]
    if not name and (matches[0].group("special") or "").lower() in ("бесплатная", "бесплатный", "бесплатное", "бесплатные"):
        name = clean_name(text[matches[0].end():])
        text = text[:matches[0].end()]
    base = name
    first_variant = VARIANT.search(name) if len(matches) > 1 else None
    if first_variant and first_variant.start() > 0:
        base = clean_name(name[:first_variant.start()].rstrip(" ("))
    variants = [first_variant.group() if first_variant else ""] + [""] * (len(matches) - 1)
    suffixes = []
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        suffix = text[match.end():end]
        if i + 1 < len(matches):
            labels = list(VARIANT.finditer(suffix))
            if labels:
                label = labels[-1]
                if label.group().lower() != "при ремонте" or label.start() > 0 and len(labels) > 1:
                    variants[i + 1] = label.group()
                    suffix = suffix[:label.start()]
        suffix = clean_text(suffix).strip(" :;|" + DASHES + ",.")
        if i + 1 < len(matches):
            suffix = suffix.rstrip(" /,")
        suffixes.append(suffix)
    offers = []
    for i, match in enumerate(matches):
        suffix = suffixes[i]
        label = variants[i]
        if label.lower().startswith("при "):
            suffix = clean_text(label + " " + suffix)
        data = normalize_price(match, suffix, currency)
        service = base + (f" ({label})" if label else "")
        if len(matches) > 1 and not label:
            # Вариант не выдумываем, но сохраняем условие в имени, если оно явно есть.
            condition = data["condition"]
            if condition and condition.lower().startswith("при "):
                service += f" ({condition})"
            else:
                data["warnings"].append("ambiguous_multiple_prices")
        offers.append((clean_name(service), match.group().strip(), data))
    return offers


def parse_html(html, site_id, split, url, section_name, section_selector=None, collected_at=""):
    if split not in ("train", "holdout"):
        raise ValueError("split must be train or holdout")
    if not all((site_id, url, section_name)):
        raise ValueError("site_id, url and section_name are required")
    url = urldefrag(url)[0]
    try:
        parsed_url = urlsplit(url)
        valid_url = parsed_url.scheme in ("http", "https") and bool(parsed_url.hostname)
    except ValueError:
        valid_url = False
    rows = extract_rows(html, section_selector)
    results = []
    seen = set()
    pending = None
    row_order = 0
    default_currency = ""
    model = ""
    footnotes = []
    headers = []

    def emit(offers, raw):
        nonlocal row_order
        row_order += 1
        row_keys = set()
        for name, raw_price, data in offers:
            if model and model.lower() not in name.lower() and not MODEL.search(name):
                name = model + " - " + name
            if not name:
                data["warnings"].append("empty_service")
            if not valid_url:
                data["warnings"].append("invalid_url")
            if data["price_type"] == "cond_free" and not data["condition"]:
                data["warnings"].append("missing_condition")
            # Удаляем только идентичные записи одного предложения в одной строке
            key = (name.casefold(), *(data[k] for k in ("price_type", "amount", "amount_max", "currency", "unit", "condition")))
            if key in row_keys:
                for record in reversed(results):
                    if record["row_order"] != row_order:
                        break
                    other = (record["service_name"].casefold(), *(record[k] for k in ("price_type", "amount", "amount_max", "currency", "unit", "condition")))
                    if other == key:
                        record["warnings"].append("duplicate_in_row_removed")
                        break
                continue
            row_keys.add(key)
            if key in seen:
                # Повторы разных строк сохраняем для честной оценки чекером
                data["warnings"].append("possible_duplicate")
            seen.add(key)
            results.append(dict(site_id=site_id, split=split, url=url, section_name=section_name,
                                row_order=row_order, service_name=name, raw_text=raw, raw_price=raw_price,
                                parser_version=VERSION, method="A", collected_at=collected_at, **data))

    def finish_pending():
        nonlocal pending
        if pending and SERVICE.search(pending[0]):
            offers = make_offers(pending[0], "", [])
            offers[0][2]["warnings"].append("inferred_missing")
            emit(offers, pending[1])
        pending = None

    for kind, raw, cells in rows:
        text = clean_text(" ".join(cells))
        if kind == "heading":
            finish_pending()
            model = text if MODEL.search(text) and not find_prices(text) else ""
            continue
        if kind == "table_boundary":
            finish_pending()
            headers = []
            default_currency = ""
            continue
        if kind == "header" or (kind == "row" and re.match(r"^(?:услуг[аи]|наименование|вид работ|работ[аы])\b", cells[0], re.I) and re.search(r"\b(?:цена|стоимость|тариф)\b", text, re.I)):
            finish_pending()
            headers = cells
            found = re.search(CURRENCY, text, re.I)
            default_currency = currency_code(found.group()) if found else ""
            continue
        if FOOTNOTE.match(text) and not find_prices(text):
            footnotes.append(raw)
            continue
        if not text and kind != "row":
            continue
        if NOISE.search(text) or SECTION.fullmatch(text):
            finish_pending()
            continue
        if kind == "row" and len(cells) >= 2:
            finish_pending()
            name = clean_name(cells[0]).rstrip("* ").strip()
            for i, cell in enumerate(cells[1:], 1):
                header = headers[i] if i < len(headers) else ""
                if re.search(r"\bмодель\b", header, re.I) and not re.search(r"\b(?:цена|стоимость|тариф)\b", header, re.I) and cell:
                    name = clean_text(name + " " + cell)
            offers = []
            for i, cell in enumerate(cells[1:], 1):
                header = headers[i] if i < len(headers) else ""
                # Столбцы сроков, модели и условий не являются ценовыми полями.
                non_price = re.search(r"\b(?:срок|время|гарантия|модель|условия|примечание|описание)\b", header, re.I)
                if non_price and not re.search(r"\b(?:цена|стоимость|тариф)\b", header, re.I):
                    if offers and cell and re.search(r"\b(?:условия|примечание)\b", header, re.I):
                        data = offers[-1][2]
                        data["condition"] = clean_text(data["condition"] + " " + cell)
                        if data["price_type"] == "free":
                            data["price_type"] = "cond_free"
                    continue
                slash = expand_slash(cell)
                if slash:
                    for label, price_text in slash:
                        offers.extend(make_offers(f"{name} ({label})", price_text, find_prices(price_text), default_currency))
                    continue
                label, price_text, matches = text_prices(cell, default_currency, bare=True)
                if matches:
                    header_variant = VARIANT.search(header)
                    variant = label or (header_variant.group() if header_variant else "")
                    service = clean_text(name + " " + variant) if len(matches) > 1 else name + (f" ({variant})" if variant else "")
                    offers.extend(make_offers(service, price_text, matches, default_currency))
                elif not cell or MISSING.fullmatch(cell):
                    header = headers[i] if i < len(headers) else ""
                    header_variant = VARIANT.search(header)
                    service = name + (f" ({header_variant.group()})" if header_variant else "")
                    offers.extend(make_offers(service, "", []))
                elif offers:
                    data = offers[-1][2]
                    data["condition"] = clean_text(data["condition"] + " " + cell)
                    if data["price_type"] == "free":
                        data["price_type"] = "cond_free"
                else:
                    name = clean_text(name + " " + cell)
            if not offers and name:
                offers = make_offers(name, "", [])
            if offers:
                emit(offers, raw)
            continue
        name, price_text, matches = text_prices(text)
        if matches:
            # Цена отдельным блоком относится к ближайшему названию услуги
            if not name and pending:
                name, previous_raw = pending
                raw = previous_raw + " | " + raw
                pending = None
            else:
                finish_pending()
            if name or (matches[0].group("special") or "").lower().startswith("бесплатн"):
                emit(make_offers(name, price_text, matches), raw)
        else:
            finish_pending()
            missing = re.fullmatch(rf"(.+?)\s+[{DASHES}:]\s*(?:{DASH_CLASS}+|нет данных|н/д|не указано)", text, re.I)
            if missing:
                emit(make_offers(clean_name(missing.group(1)), "", []), raw)
            else:
                pending = (clean_name(text), raw)
    finish_pending()
    for record in results:
        markers = re.findall(r"\*+|\[\d+\]", record["raw_text"])
        for note in footnotes:
            marker = re.match(r"(?:\*+|\[\d+\])", note).group()
            # Одинарная звёздочка не должна совпадать с двойной.
            if marker in markers and note not in record["raw_text"]:
                record["raw_text"] += " | " + note
                record["condition"] = clean_text(record["condition"].removesuffix(marker).strip() + " " + note)
                if record["price_type"] == "free":
                    record["price_type"] = "cond_free"
    return results


def write_csv(records, output, template=None, audit=False):
    """audit=False: 14 колонок контракта; audit=True: те же + служебные поля (warnings, raw_price...)."""
    fields = CONTRACT + EXTRA if audit else CONTRACT
    if template:
        with open(template, encoding="utf-8-sig", newline="") as file:
            fields = next(csv.reader(file), [])
        missing = set(FIELDS) - set(fields)
        if missing or len(fields) != len(set(fields)):
            raise ValueError("Invalid predictions template: missing or duplicate columns: " + ", ".join(sorted(missing)))
    with open(output, "w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for record in records:
            row = dict(record)
            row["warnings"] = ";".join(row.get("warnings", []))
            writer.writerow(row)


def main():
    cli = argparse.ArgumentParser(description="Parser A: HTML price section to CSV")
    cli.add_argument("html", type=Path)
    cli.add_argument("--site-id", required=True)
    cli.add_argument("--split", required=True, choices=["train", "holdout"])
    cli.add_argument("--url", required=True)
    cli.add_argument("--section-name", required=True)
    cli.add_argument("--selector")
    cli.add_argument("--collected-at", default="", help="Дата из манифеста загрузчика")
    cli.add_argument("--template", type=Path)
    cli.add_argument("--output", type=Path, default=Path("predictions_a.csv"))
    args = cli.parse_args()
    try:
        records = parse_html(args.html.read_bytes(), args.site_id, args.split, args.url, args.section_name, args.selector, args.collected_at)
        write_csv(records, args.output, args.template)
        write_csv(records, args.output.with_name(args.output.stem + "_audit.csv"), audit=True)
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    print(f"Extracted: {len(records)}; output: {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
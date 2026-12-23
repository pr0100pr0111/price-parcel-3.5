import argparse
import csv
import re
import sys
from pathlib import Path
from urllib.parse import urldefrag, urlsplit

if __package__:
    from .html_reader import extract_rows, FOOTNOTE, HEADER_NAME
    from .normalization import DASHES, DASH_CLASS, CURRENCY, MISSING, clean_text, currency_code, find_prices, normalize_price
else:
    from html_reader import extract_rows, FOOTNOTE, HEADER_NAME
    from normalization import DASHES, DASH_CLASS, CURRENCY, MISSING, clean_text, currency_code, find_prices, normalize_price

VERSION = "1.5.0-experimental"

# Обычная выгрузка (14 колонок) и дополнительные поля для проверки.
FIELDS = "site_id split url section_name row_order service_name price_type amount amount_max currency unit condition".split()
CONTRACT = FIELDS + ["raw_text", "parser_version"]
EXTRA = "raw_price warnings method collected_at".split()

# Шаблоны распознают названия услуг, шум, модели телефонов и условия.
SERVICES = ("ремонт|замена|диагностика|настройка|установка|чистка|очистка|"
            "восстановление|обслуживание|прошивка|разборка|сборка|пайка|проверка|"
            "разблокировка|переклейка|профилактика|дисплей|экран|аккумулятор|"
            "батарея|камера|разъ[её]м|динамик|микрофон|кнопка|корпус|стекло")
SERVICE = re.compile(r"^(?:" + SERVICES + r")\b", re.I)
NOISE = re.compile(
    r"^(?:гарантия\b|телефон\s*[:+]|тел\.|контакты\b|адрес\b|режим работы\b|"
    r"скидка\b|акция\b|итого\b|прайс(?:-лист)?$|цены$|услуги$|"
    r"наименование(?: услуги)?$|цена(?:[, ]+.*)?$)", re.I
)
SECTION = re.compile(r"^(?:ремонт|обслуживание) (?:смартфонов|телефонов|планшетов)(?: и планшетов)?$", re.I)
MODEL = re.compile(r"\b(?:iPhone|iPad|Samsung|Galaxy|Xiaomi|Redmi|POCO|Honor|Huawei|Realme|Pixel|OnePlus)\b", re.I)
VARIANT = re.compile(
    r"(?:без|с) разборк(?:и|ой)|(?:без|с) запчаст(?:ей|ями)|"
    r"оригинал(?:ьный)?|аналог|при отказе(?: от ремонта)?|при ремонте", re.I
)
MARKER = re.compile(r"\*+|\[\d+\]")
PRICE_HEADER = re.compile(r"\b(?:цена|стоимость|тариф)\b", re.I)
CONDITION_HEADER = re.compile(r"\b(?:услови[ея]|примечани[ея])\b", re.I)
FREE_REPAIR = re.compile(
    r"\(\s*(?:бесплатно\s+при ремонте|в случае ремонта\s+бесплатно|"
    r"при ремонте\s+бесплатно)\s*\)", re.I
)
OTHER_HEADER = re.compile(r"\b(?:сроки?|время|гарантия|модель|описание|акции|связаться)\b", re.I)
SLASH = re.compile(
    r"^\s*(\d[\d ]*)\*?((?:\s*/\s*\d[\d ]*\*?)+)\s*"
    r"(?:р\.?|руб\.?|₽)\s*(?:\((.+)\))?\s*$", re.I
)


def clean_name(text):
    return clean_text(text).strip(" :;|" + DASHES + "/,.")


def join_conditions(parts):
    """Объединяем условия через точку с запятой без повторов."""
    conditions = []
    for part in parts:
        for item in part.split(";"):
            item = clean_text(item).strip(" ;")
            if item and item not in conditions:
                conditions.append(item)
    return "; ".join(conditions)


def add_conditions(data, conditions):
    data["condition"] = join_conditions([data["condition"]] + conditions)
    if data["price_type"] == "free" and data["condition"]:
        data["price_type"] = "cond_free"


def expand_slash(cell):
    """Пример: 500/700 р. (простая/сложная) - две разные цены."""
    match = SLASH.match(cell)
    if not match:
        return []

    amounts = [match.group(1).strip()]
    for part in match.group(2).split("/"):
        number = part.strip(" *")
        if number:
            amounts.append(number)

    labels = []
    for part in (match.group(3) or "").split("/"):
        labels.append(part.strip())
    labeled = len(labels) == len(amounts) and all(labels) and len(set(labels)) == len(labels)

    variants = []
    for i in range(len(amounts)):
        if labeled:
            label = labels[i]
            condition = label
        else:
            label = f"вариант {i + 1}"
            condition = ""
        variants.append((label, amounts[i] + " р.", condition))
    return variants


def text_prices(text, default_currency="", bare=False):
    """Отделяем название услуги от цены, затем ищем денежные выражения."""
    text = clean_text(text)

    # Например: "Ремонт - 500 руб." или "Ремонт: 500 руб.".
    for separator in re.finditer(rf"\s+{DASH_CLASS}\s+|:\s+", text):
        left = text[:separator.start()]
        right = text[separator.end():]
        # Не принимаем тире внутри денежного диапазона за разделитель.
        ends_with_amount = re.search(r"(?<![\w.])\d{3,}(?: \d{3})*\s*$", left)
        if ends_with_amount and re.match(r"\d", right) and not MODEL.search(left[-25:]):
            continue
        if left and not find_prices(left):
            matches = find_prices(right, default_currency, bare)
            if matches and matches[0].start() == 0:
                return clean_name(left), right, matches

    matches = find_prices(text, default_currency, bare)
    name = text
    if matches:
        name = text[:matches[0].start()]
    return clean_name(name), text, matches


def make_offers(name, text, matches, currency=""):
    """Одно предложение: (название, исходная цена, нормализованные поля)."""
    if not matches:
        return [(name, "", normalize_price(None))]

    first = matches[0]
    special = (first.group("special") or "").lower()
    if not name and special in ("бесплатная", "бесплатный", "бесплатное", "бесплатные"):
        name = clean_name(text[first.end():])
        text = text[:first.end()]

    base = name
    labels = [""] * len(matches)
    if len(matches) > 1:
        first_variant = VARIANT.search(name)
        if first_variant:
            labels[0] = first_variant.group()
            if first_variant.start() > 0:
                base = clean_name(name[:first_variant.start()].rstrip(" ("))

    # У каждой цены есть свой текст после неё, вплоть до следующей цены.
    suffixes = []
    for i, match in enumerate(matches):
        end = len(text)
        if i + 1 < len(matches):
            end = matches[i + 1].start()
        suffix = text[match.end():end]

        if i + 1 < len(matches):
            found_labels = list(VARIANT.finditer(suffix))
            if found_labels:
                label = found_labels[-1]
                if label.group().lower() != "при ремонте" or (label.start() > 0 and len(found_labels) > 1):
                    labels[i + 1] = label.group()
                    suffix = suffix[:label.start()]

        suffix = clean_text(suffix).strip(" :;|" + DASHES + ",.")
        if i + 1 < len(matches):
            suffix = suffix.rstrip(" /,")
        suffixes.append(suffix)

    offers = []
    for i, match in enumerate(matches):
        label = labels[i]
        suffix = suffixes[i]
        if label.lower().startswith("при "):
            suffix = clean_text(label + " " + suffix)
        data = normalize_price(match, suffix, currency)

        service = base
        if label:
            service += f" ({label})"
        elif len(matches) > 1:
            condition = data["condition"]
            if condition.lower().startswith("при "):
                service += f" ({condition})"
            else:
                data["warnings"].append("ambiguous_multiple_prices")

        offers.append((clean_name(service), match.group().strip(), data))
    return offers


def column_name(headers, index):
    if index < len(headers):
        return headers[index]
    return ""


def with_variant(name, variant):
    if variant:
        return f"{name} ({variant})"
    return name


def paid_and_free(name, cell, currency):
    """"500 руб. (бесплатно при ремонте)" - две отдельные цены."""
    cell = clean_text(FREE_REPAIR.sub("", cell))
    _, text, matches = text_prices(cell, currency, bare=True)
    if not matches:
        return []
    for match in matches:
        if match.group("special"):
            return []

    free = make_offers(with_variant(name, "при ремонте"), "бесплатно при ремонте",
                       find_prices("бесплатно при ремонте"), "RUB")
    paid = make_offers(with_variant(name, "без ремонта"), text, matches, currency)
    for _, _, data in paid:
        data["condition"] = join_conditions(["без ремонта", data["condition"]])
    return free + paid


def parse_table_row(cells, headers, currency):
    """Извлекаем предложения из одной строки таблицы."""
    name_index = 0
    for i, header in enumerate(headers[:len(cells)]):
        if re.fullmatch(r"(?:возможная работа|вид работы|наименование услуги|услуга)", header, re.I):
            name_index = i
            break
    name = clean_name(cells[name_index]).rstrip("* ").strip()
    for i in range(1, len(cells)):
        if i == name_index:
            continue
        header = column_name(headers, i)
        if re.search(r"\bмодель\b", header, re.I) and not PRICE_HEADER.search(header) and cells[i]:
            name = clean_text(name + " " + cells[i])

    # Если у таблицы есть столбцы цены, остальные числа ценами не считаем.
    has_price_column = False
    for header in headers[1:]:
        if PRICE_HEADER.search(header):
            has_price_column = True

    common_conditions = []
    offers = []
    name_free = FREE_REPAIR.search(name)
    if name_free:
        name = clean_name(FREE_REPAIR.sub("", name))

    for i in range(1, len(cells)):
        if i == name_index:
            continue
        cell = cells[i]
        header = column_name(headers, i)
        is_price = PRICE_HEADER.search(header)
        if name_index and i < name_index and not is_price and not CONDITION_HEADER.search(header):
            continue

        if CONDITION_HEADER.search(header) and not is_price:
            if cell:
                common_conditions.append(cell)
            continue
        if not is_price and (has_price_column or OTHER_HEADER.search(header)):
            continue

        if name_free or FREE_REPAIR.search(cell):
            alternatives = paid_and_free(name, cell, currency)
            if alternatives:
                offers.extend(alternatives)
                continue

        variants = expand_slash(cell)
        if variants:
            for label, price, condition in variants:
                extracted = make_offers(with_variant(name, label), price, find_prices(price), currency)
                for _, _, data in extracted:
                    data["condition"] = join_conditions([data["condition"], condition])
                    if not condition:
                        data["warnings"].append("unlabeled_price_variant")
                offers.extend(extracted)
            continue

        label, text, matches = text_prices(cell, currency, bare=True)
        header_variant = VARIANT.search(header)
        variant = ""
        if header_variant:
            variant = header_variant.group()

        if matches:
            if label:
                variant = label
            if len(matches) > 1:
                service = clean_text(name + " " + variant)
            else:
                service = with_variant(name, variant)
            extracted = make_offers(service, text, matches, currency)

            if variant and len(matches) == 1:
                for _, _, data in extracted:
                    data["condition"] = join_conditions([variant, data["condition"]])
                    if data["price_type"] == "free":
                        data["price_type"] = "cond_free"
            offers.extend(extracted)

        elif not cell or MISSING.fullmatch(cell):
            absent = make_offers(with_variant(name, variant), "", [])
            if cell:
                absent[0][2]["condition"] = cell
            offers.extend(absent)

        elif offers:
            data = offers[-1][2]
            data["condition"] = clean_text(data["condition"] + " " + cell)
            if data["price_type"] == "free":
                data["price_type"] = "cond_free"
        else:
            name = clean_text(name + " " + cell)

    if not offers and name:
        offers = make_offers(name, "", [])
    for _, _, data in offers:
        add_conditions(data, common_conditions)
    return offers


def parse_block(cells):
    """Извлекаем цену из карточки услуги (не из таблицы)."""
    if not cells:
        return []
    name = cells[0]
    first = 1
    if MODEL.search(name) and len(cells) > 1 and SERVICE.search(cells[1]):
        name = clean_text(name + " " + cells[1])
        first = 2

    candidates = []
    for i in range(first, len(cells)):
        matches = find_prices(cells[i])
        if matches and matches[0].start() == 0:
            candidates.append((i, matches))
    if not candidates:
        # В карточках без таблицы название и цена могут быть одним текстом.
        if len(cells) == 1:
            inline_name, price_text, matches = text_prices(name)
            if inline_name and matches:
                return make_offers(inline_name, price_text, matches, "RUB")
        # Иногда сумма и знак валюты находятся в соседних span.
        price_text = clean_text(" ".join(cells[first:]))
        matches = find_prices(price_text)
        if matches and matches[0].start() == 0:
            return make_offers(name, price_text, matches, "RUB")
        offers = make_offers(name, "", [])
        offers[0][2]["warnings"].append("inferred_missing")
        return offers

    i, matches = candidates[0]
    offers = make_offers(name, cells[i], matches, "RUB")
    conditions = []
    for text in cells[i + 1:]:
        if re.match(r"^(?:при|без|с учетом|только|если|уточняется|состав услуги|за работу|детал[ьи]|запчаст[ьи]|работа с)\b", text, re.I):
            conditions.append(text)
    for text in cells[first:i]:
        if re.search(r"\+\s*\d", text) and find_prices(text):
            conditions.append(text)

    for _, _, data in offers:
        add_conditions(data, conditions)
        if len(candidates) > 1:
            data["warnings"].append("ambiguous_block_prices")
    return offers


def save_pending(prepared, pending, model):
    """Если после названия услуги так и не встретилась цена, сохраняем missing."""
    if pending and SERVICE.search(pending[0]):
        name, raw = pending
        offers = make_offers(name, "", [])
        offers[0][2]["warnings"].append("inferred_missing")
        prepared.append((offers, raw, model))
    return None


def prepare_rows(rows):
    """Разбираем HTML-строки. Результат ещё не содержит метаданные и CSV."""
    prepared = []
    footnotes = []
    pending = None  # название, для которого ждём цену в следующем блоке
    headers = []
    currency = ""
    model = ""

    for kind, raw, cells in rows:
        text = clean_text(" ".join(cells))

        if kind == "heading":
            pending = save_pending(prepared, pending, model)
            model = ""
            if MODEL.search(text) and not find_prices(text):
                model = text
            continue

        if kind == "table_boundary":
            pending = save_pending(prepared, pending, model)
            headers = []
            currency = ""
            continue

        is_header = kind == "header" or (
            kind == "row" and HEADER_NAME.match(cells[0]) and PRICE_HEADER.search(text)
        )
        if is_header:
            pending = save_pending(prepared, pending, model)
            headers = cells
            found = re.search(CURRENCY, text, re.I)
            currency = ""
            if found:
                currency = currency_code(found.group())
            elif PRICE_HEADER.search(text):
                currency = "RUB"
            continue

        if kind == "note" or FOOTNOTE.match(text):
            if raw not in footnotes:
                footnotes.append(raw)
            continue

        if kind == "block":
            pending = save_pending(prepared, pending, model)
            prepared.append((parse_block(cells), raw, model))
            continue

        if not text and kind != "row":
            continue
        if NOISE.search(text) or SECTION.fullmatch(text):
            pending = save_pending(prepared, pending, model)
            continue

        if kind == "row" and len(cells) >= 2:
            pending = save_pending(prepared, pending, model)
            offers = parse_table_row(cells, headers, currency)
            if offers:
                prepared.append((offers, raw, model))
            continue

        # Простой текст вне таблицы: название рядом с ценой.
        name, price_text, matches = text_prices(text)
        if matches:
            if not name and pending:
                name, previous_raw = pending
                raw = previous_raw + " | " + raw
                pending = None
            else:
                pending = save_pending(prepared, pending, model)

            special = (matches[0].group("special") or "").lower()
            if name or special.startswith("бесплатн"):
                prepared.append((make_offers(name, price_text, matches), raw, model))
        else:
            pending = save_pending(prepared, pending, model)
            missing = re.fullmatch(
                rf"(.+?)\s+[{DASHES}:]\s*(?:{DASH_CLASS}+|нет данных|н/д|не указано)", text, re.I
            )
            if missing:
                offers = make_offers(clean_name(missing.group(1)), "", [])
                prepared.append((offers, raw, model))
            else:
                pending = (clean_name(text), raw)

    save_pending(prepared, pending, model)
    return prepared, footnotes


def offer_key(name, data):
    """Ключ для поиска повторов. Одинаковая цена сама по себе не дубль."""
    return (name.casefold(), data["price_type"], data["amount"], data["amount_max"],
            data["currency"], data["unit"], data["condition"])


def make_records(prepared, metadata, valid_url):
    """Добавляем метаданные и номера строк, отмечаем дубли."""
    results = []
    seen = set()

    for row_order, (offers, raw, model) in enumerate(prepared, 1):
        row_records = {}
        for name, raw_price, data in offers:
            if model and model.lower() not in name.lower() and not MODEL.search(name):
                name = model + " - " + name
            if not name:
                data["warnings"].append("empty_service")
            if not valid_url:
                data["warnings"].append("invalid_url")
            if data["price_type"] == "cond_free" and not data["condition"]:
                data["warnings"].append("missing_condition")

            key = offer_key(name, data)
            if key in row_records:
                row_records[key]["warnings"].append("duplicate_in_row_removed")
                continue
            if key in seen:
                data["warnings"].append("possible_duplicate")
            seen.add(key)

            record = metadata.copy()
            record.update(data)
            record["row_order"] = row_order
            record["service_name"] = name
            record["raw_text"] = raw
            record["raw_price"] = raw_price
            row_records[key] = record
            results.append(record)
    return results


def note_condition(note):
    match = FOOTNOTE.match(note)
    body = note
    if match:
        body = match.group("body")
    if body.casefold().rstrip(".") == "указана стоимость работ без стоимости запчасти":
        return "Без стоимости запчасти"
    return body


def attach_footnotes(records, footnotes):
    """Учитываем только сноски с тем же маркером (*, ** и т. д.)."""
    for record in records:
        markers = set(MARKER.findall(record["raw_text"]))
        attached = set()
        note_conditions = []
        record["condition"] = clean_text(MARKER.sub("", record["condition"])).strip(" ;")

        for note in footnotes:
            match = FOOTNOTE.match(note)
            if match:
                marker = match.group("marker")
                if marker not in markers:
                    continue
                attached.add(marker)
            if note not in record["raw_text"]:
                record["raw_text"] += " | " + note
            note_conditions.append(note_condition(note))

        record["condition"] = join_conditions(note_conditions + [record["condition"]])
        if markers - attached:
            record["warnings"].append("unresolved_footnote")
        if record["price_type"] == "free" and record["condition"]:
            record["price_type"] = "cond_free"


def parse_html(html, site_id, split, url, section_name, section_selector=None,
               collected_at="", locator=None, explicit_note=""):
    """Главный алгоритм. Вызывает четыре этапа обработки по очереди."""
    if split not in ("train", "holdout"):
        raise ValueError("split must be train or holdout")
    if not site_id or not url or not section_name:
        raise ValueError("site_id, url and section_name are required")

    url = urldefrag(url)[0]
    try:
        parsed = urlsplit(url)
        valid_url = parsed.scheme in ("http", "https") and bool(parsed.hostname)
    except ValueError:
        valid_url = False

    metadata = {
        "site_id": site_id,
        "split": split,
        "url": url,
        "section_name": section_name,
        "parser_version": VERSION,
        "method": "A",
        "collected_at": collected_at,
    }
    # Эти четыре вызова - вся последовательность работы парсера.
    rows = extract_rows(html, section_selector, locator, explicit_note)
    prepared, footnotes = prepare_rows(rows)
    records = make_records(prepared, metadata, valid_url)
    attach_footnotes(records, footnotes)
    return records


def write_csv(records, output, template=None, audit=False):
    fields = CONTRACT
    if audit:
        fields = CONTRACT + EXTRA
    if template:
        with open(template, encoding="utf-8-sig", newline="") as file:
            fields = next(csv.reader(file), [])
        if fields != CONTRACT:
            raise ValueError("Predictions template must exactly match team CSV standard")

    with open(output, "w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for record in records:
            row = record.copy()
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
    cli.add_argument("--collected-at", default="")
    cli.add_argument("--template", type=Path)
    cli.add_argument("--output", type=Path, default=Path("predictions_a.csv"))
    args = cli.parse_args()
    try:
        records = parse_html(args.html.read_bytes(), args.site_id, args.split, args.url,
                             args.section_name, args.selector, args.collected_at)
        write_csv(records, args.output, args.template)
        audit = args.output.with_name(args.output.stem + "_audit.csv")
        write_csv(records, audit, audit=True)
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    print(f"Extracted: {len(records)}; output: {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

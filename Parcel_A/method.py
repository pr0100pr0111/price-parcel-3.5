"""A. Lexical extraction within the predeclared source row, without column mapping."""

import re
from .parcel import is_old_price
from .normalization import clean_text
from priceparcel.offers import offers, normal

MONEY = re.compile(
    r"(?<!\w)(?:от +)?\d[\d ]*(?:[.,]\d+)?(?:\s*(?:/|-|до)\s*\d[\d ]*)?\s*(?:₽|руб(?:\.|лей)?|р\.|RUB)(?!\w)",
    re.I,
)
FREE = re.compile(r"^(?:бесплатно|по запросу|по договор[её]нности|уточняйте|не указано)", re.I)
NUMBER = re.compile(r"^(?:от +)?\d[\d ]*(?:[.,]\d+)?(?:\s*(?:-|до)\s*\d[\d ]*)?$", re.I)
IGNORE = re.compile(
    r"^(?:заказать|консультация|уточнить стоимость|уточнить цену|добавлено|выбрать|оформить заявку)$",
    re.I,
)


def by_text(node, container):
    parts = [
        clean_text(x)
        for x in node.find_all(string=True)
        if clean_text(x)
        and not IGNORE.match(clean_text(x))
        and not any(
            t.name in ("script", "style", "svg", "button") or is_old_price(t) for t in x.parents
        )
    ]
    if not parts:
        return
    if parts[0].isdigit() and len(parts) > 2:
        parts = parts[1:]
    name = parts[0]
    # Explicit amounts outrank bare numbers and duration estimates.
    found = []
    for i, chunk in enumerate(parts):
        part = normal(chunk)
        m = MONEY.search(part)
        if m and m.start() > 0 and re.search(r"\+\s*$", part[: m.start()]):
            continue
        if m and i == 0:
            if m.start() == 0:
                continue
            name = part[: m.start()].strip(" :-")
            found.append((3, part[m.start() :]))
        elif i and (m or FREE.match(part)):
            found.append((3, part))
        elif i and NUMBER.fullmatch(part):
            found.append((1, part))
    price = max(found, key=lambda v: v[0])[1] if found else ""
    if "/" in price:
        detail = next((x for x in parts if x.startswith("(") and "/" in x), "")
        if detail:
            price += " " + detail
    if (
        len(parts) > 2
        and re.match(r"^(?:iphone|ipad|samsung|xiaomi)\b", name, re.I)
        and re.match("замена|ремонт", parts[1], re.I)
    ):
        name += " — " + parts[1]
    note = ""
    if (
        name.endswith("*")
        and "без стоимости запчасти"
        in clean_text(container.parent.parent.get_text(" ", strip=True)).lower()
    ):
        note = "Без стоимости запчасти"
    yield from offers(name, price, note)

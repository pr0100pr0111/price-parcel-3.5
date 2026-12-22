"""Normalisation shared after A or B has chosen a service and price span."""

import re
from Parcel_A.normalization import find_prices, normalize_price, normalize_amount, clean_text
from .archive import location, raw
from .evaluation import identity


def normal(s):
    return clean_text(s).replace("–", "-").replace("—", "-")


def offers(title, value, note=""):
    name = clean_text(title).strip(" |:").rstrip("*").strip()
    if not name or not any(c.isalpha() for c in name):
        return
    value = normal(value)
    note = clean_text(note)
    unit = "услуга"
    if re.search(r"\b1\s*шт\b", name, re.I):
        unit = "шт"
    u = re.search(r"(?:/|за +)(сут(?:ки)?|час|шт)\b", value, re.I)
    if u:
        unit = {"сут": "сутки"}.get(u[1].lower(), u[1].lower())
        value = value[: u.start()].strip()

    def result(label, ty, amt="", high="", cond=""):
        return dict(
            service_name=label,
            price_type=ty,
            amount=amt,
            amount_max=high,
            currency="RUB" if amt else "",
            unit=unit,
            condition=cond,
        )

    # A slash may separate two alternatives. Do not treat it as a range.
    pair = re.fullmatch(
        r"(?:от +)?([\d ]+)\s*/\s*([\d ]+)\s*(?:р\.?|руб\.?|₽)?\s*(?:\((.*)\))?", value, re.I
    )
    if pair:
        options = (pair[3] or "").split("/")
        for i in [0, 1]:
            detail = (
                options[i].strip() if len(options) == 2 else f"вариант {i + 1}; условие не указано"
            )
            yield result(
                f"{name} ({detail})",
                "from" if value.lower().startswith("от ") else "exact",
                normalize_amount(pair[i + 1]),
                cond="; ".join(filter(None, [note, detail])),
            )
        return
    conditional = re.search(
        r"(?:бесплатно\s+при ремонте|в случае ремонта бесплатно)", name + " " + value, re.I
    )
    paid = re.search(r"(?P<low>от\s+)?(?P<amount>[1-9][\d ]*)\s*(?:р\.|руб\.?|₽)", value, re.I)
    if conditional and paid:
        base = re.sub(r"\s*\([^)]*бесплатно[^)]*\)", "", name, flags=re.I).strip()
        yield result(
            base + " (платно)",
            "from" if paid["low"] else "exact",
            normalize_amount(paid["amount"]),
            cond="без ремонта",
        )
        yield result(base + " (при ремонте)", "cond_free", "0", cond="при ремонте")
        return
    matches = find_prices(value, "RUB", bare=True)
    if not matches:
        yield result(name, "missing", cond="; ".join(filter(None, [value, note])))
        return
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(value)
        suffix = value[m.end() : end].strip(" (),;.|")
        d = normalize_price(m, suffix, "RUB")
        if "negative_amount" in d["warnings"] or "reversed_range" in d["warnings"]:
            yield result(name, "missing", cond=value)
            continue
        label = name
        if len(matches) > 1:
            before = value[matches[i - 1].end() if i else 0 : m.start()].strip(" ()/.,;")
            label += f" ({before or 'вариант ' + str(i + 1)})"
        cond = d["condition"]
        if d["price_type"] == "missing" and not cond:
            cond = value
        if cond == "за работу":
            cond = "Запчасть отдельно"
        cond = "; ".join(dict.fromkeys(filter(None, [note, cond])))
        yield result(label, d["price_type"], d["amount"], d["amount_max"], cond)


def extract(p, container, nodes, method):
    from Parcel_A.method import by_text
    from parser_B.parse_tables import by_structure

    function = {"A": by_text, "B": by_structure}[method]
    for i, node in enumerate(nodes, 1):
        seen = set()
        for fields in function(node, container):
            out = dict(
                location(p, i), **fields, raw_text=raw(node), parser_version=method + "-2.0.0"
            )
            key = identity(out)
            if key not in seen:
                yield out
                seen.add(key)

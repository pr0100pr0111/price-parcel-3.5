import re
from decimal import Decimal

NUMBER = r"(?:[0-9]{1,3}(?: [0-9]{3})+|[0-9]+)(?:[.,][0-9]{1,2})?(?![0-9]|[.,][0-9])"
CURRENCY = r"(?:₽|€|\$|(?:руб(?:лей|ля|ль)?\.?|р\.|RUB|USD|EUR)(?!\w))"
SPECIAL = r"бесплатно|бесплатн(?:ая|ый|ое|ые)|по запросу|по договор[её]нности|договорная|уточняйте(?: цену)?|(?:цена )?не указан[ао]|нет цены"

PRICE = re.compile(
    rf"(?<![\w.,])(?:(?P<bound>от|до) +)?"
    rf"(?P<prefix>{CURRENCY})? *(?P<amount>-?{NUMBER})"
    rf"(?: *(?P<first_currency>{CURRENCY})? *(?:[-–—]|\bдо\b) *(?P<upper>-?{NUMBER}))?"
    rf" *(?P<currency>{CURRENCY})?"
    rf"|(?<!\w)(?P<special>{SPECIAL})(?!\w)",
    re.I,
)
UNIT = re.compile(
    r"^(?:/\s*|за +(?:1 +)?)(час|минут[ау]|шт\.?|штук[ау]|услуг[ау]|комплект)(?!\w)", re.I
)
MISSING = re.compile(r"^(?:[-–—]+|нет данных|н/?д|н/?а|не указано|по запросу|договорная)$", re.I)


def clean_text(value):
    return re.sub(r"\s+", " ", value).strip()


def normalize_amount(value):
    return format(Decimal(clean_text(value).replace(" ", "").replace(",", ".")), "f")


def currency_code(value):
    if not value:
        return ""
    value = value.lower()
    if value in ("$", "usd"):
        return "USD"
    if value in ("€", "eur"):
        return "EUR"
    return "RUB"


def find_prices(text, default_currency="", bare=False):
    # Число без валюты допускается только в явно заданном ценовом поле
    text = clean_text(text)
    matches = []
    position = 0
    while match := PRICE.search(text, position):
        position = match.end()
        explicit = any(match.group(k) for k in ("prefix", "first_currency", "currency"))
        if match.group("special") or explicit or (bare and default_currency and match.start() == 0):
            matches.append(match)
        else:
            position = match.start() + 1
    return matches


def normalize_price(match, suffix="", default_currency=""):
    suffix = clean_text(suffix).strip(" ,;:|---.")
    unit = ""
    unit_match = UNIT.match(suffix)
    if unit_match:
        unit = unit_match.group(1).lower().rstrip(".")
        unit = {"минуту": "минута", "штуку": "шт", "штука": "шт", "услугу": "услуга"}.get(
            unit, unit
        )
        suffix = suffix[unit_match.end() :].strip(" ,;:|---.")
    condition = "" if suffix.lower() in ("", ".", "или", "и", "без условий") else suffix
    result = dict(
        price_type="missing",
        amount="",
        amount_max="",
        currency="",
        unit=unit,
        condition=condition,
        warnings=[],
    )
    if match is None:
        return result
    special = match.group("special")
    if special:
        if special.lower().startswith("бесплатн"):
            result.update(
                price_type="cond_free" if condition else "free",
                amount="0",
                currency=default_currency,
            )
        else:
            result["warnings"].append("non_numeric_price")
        return result
    amount = normalize_amount(match.group("amount"))
    currencies = [
        currency_code(match.group(k))
        for k in ("prefix", "first_currency", "currency")
        if match.group(k)
    ]
    currency = currencies[-1] if currencies else default_currency
    if len(set(currencies)) > 1:
        result["warnings"].append("mixed_currency")
        currency = ""
    bound = (match.group("bound") or "").lower()
    if bound == "до" and not match.group("upper"):
        result["warnings"].append("unsupported_upper_bound")
        result["condition"] = clean_text(match.group() + " " + condition)
        return result
    upper = normalize_amount(match.group("upper")) if match.group("upper") else ""
    if upper:
        kind = "range"
    elif bound == "от":
        kind = "from"
    elif Decimal(amount) == 0:
        kind = "cond_free" if condition else "free"
    else:
        kind = "exact"
    if Decimal(amount) < 0 or (upper and Decimal(upper) < 0):
        result["warnings"].append("negative_amount")
    if upper and Decimal(upper) < Decimal(amount):
        result["warnings"].append("reversed_range")
    if max(Decimal(amount), Decimal(upper or amount)) > 10_000_000:
        result["warnings"].append("large_amount")
    result.update(price_type=kind, amount=amount, amount_max=upper, currency=currency)
    return result

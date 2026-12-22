"""Offline evaluation. Matching never uses prices or conditions."""

import csv
import json
import re
import unicodedata
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from difflib import SequenceMatcher
from pathlib import Path
from urllib.parse import urlsplit

FIELDS = ["service_name", "price_type", "amount", "amount_max", "currency", "unit", "condition"]
REQUIRED = [
    "site_id",
    "split",
    "url",
    "section_name",
    "row_order",
    *[f for f in FIELDS if f != "amount_max"],
]
TYPES = {"exact", "from", "range", "free", "cond_free", "missing"}
METRICS = {
    "service_name": "name_acc",
    "price_type": "type_acc",
    "amount": "amount_acc",
    "amount_max": "amount_max_acc",
    "currency": "currency_acc",
    "unit": "unit_acc",
    "condition": "cond_acc",
}


def text(value):
    return " ".join(
        unicodedata.normalize("NFKC", str(value or "")).casefold().replace("ё", "е").split()
    )


def number(value):
    if value is None or str(value).strip() == "":
        return None
    try:
        n = Decimal(re.sub(r"\s+", "", str(value)).replace(",", "."))
    except InvalidOperation:
        raise ValueError(f"Некорректная сумма: {value!r}")
    if not n.is_finite():
        raise ValueError(f"Неконечная сумма: {value!r}")
    return n


def read_csv(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        missing = set(REQUIRED) - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"{path}: нет колонок {sorted(missing)}")
        return [dict(row, amount_max=row.get("amount_max", "")) for row in reader]


def write_csv(path, rows, fields):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def validate(row):
    problems = []
    name = text(row.get("service_name"))
    if len(name) < 3 or not any(c.isalpha() for c in name):
        problems.append("service_name")
    p = row.get("price_type")
    if p not in TYPES:
        problems.append("price_type")
    try:
        a, b = number(row.get("amount")), number(row.get("amount_max"))
    except ValueError:
        return problems + ["invalid_amount"]
    if p == "missing":
        if a is not None or b is not None or row.get("currency"):
            problems.append("missing_with_price")
    elif p in TYPES:
        if a is None or a < 0:
            problems.append("amount_required_nonnegative")
        if row.get("currency") != "RUB":
            problems.append("currency")
    if p in {"free", "cond_free"} and a != 0:
        problems.append("free_requires_zero")
    if p == "cond_free" and not text(row.get("condition")):
        problems.append("condition_required")
    if p == "range" and (a is None or b is None or b < a):
        problems.append("range_bounds")
    if p != "range" and b is not None:
        problems.append("unexpected_amount_max")
    if a is not None and (a > 150000 or 0 < a <= 50):
        problems.append("suspicious_amount")
    url = urlsplit(row.get("url", ""))
    if url.scheme not in {"http", "https"} or not url.hostname:
        problems.append("url")
    if not text(row.get("unit")):
        problems.append("unit")
    return problems


def place(row):
    # Preserve path case and query: different model URLs must not collapse.
    return (
        row["site_id"],
        row["url"].split("#")[0],
        text(row["section_name"]),
        str(int(row["row_order"])),
    )


def identity(row):
    return (*place(row), text(row["service_name"]))


def check_gold(gold):
    if not gold:
        raise ValueError("Эталон пуст")
    seen, splits = set(), {}
    for i, row in enumerate(gold, 2):
        # Plausibility is a review flag, not a schema violation.
        errors = [e for e in validate(row) if e != "suspicious_amount"]
        if not row.get("raw_text") or not row.get("labeled_by"):
            errors.append("raw_text/labeled_by_required")
        if row["split"] not in {"train", "holdout"}:
            errors.append("split")
        if not row["section_name"] or not row["row_order"].isdigit() or int(row["row_order"]) < 1:
            errors.append("locator")
        if errors:
            raise ValueError(f"Эталон, строка {i}: {errors}")
        key = identity(row)
        if key in seen:
            raise ValueError(f"Повтор ключа эталона: {key}; варианты включите в service_name")
        seen.add(key)
        if row["site_id"] in splits and splits[row["site_id"]] != row["split"]:
            raise ValueError("Один сайт находится в двух выборках")
        splits[row["site_id"]] = row["split"]


def match_rows(gold, predictions):
    """Maximum-cardinality bipartite matching within the same locator.

    Candidate names have similarity >= .6. Augmenting paths ensure one-to-one
    matching even with several services in one source row. Price fields are ignored.
    """
    candidates = {}
    by_place = defaultdict(list)
    for j, p in enumerate(predictions):
        by_place[place(p)].append(j)
    for i, g in enumerate(gold):
        scores = [
            (
                SequenceMatcher(
                    None, text(g["service_name"]), text(predictions[j]["service_name"])
                ).ratio(),
                j,
            )
            for j in by_place[place(g)]
        ]
        candidates[i] = [
            j for score, j in sorted(scores, key=lambda x: (-x[0], x[1])) if score >= 0.6
        ]
    owners = {}

    def assign(i, visited):
        # First try an unclaimed close name. Otherwise a weaker candidate
        # can unnecessarily displace a perfect match in the same row.
        for j in sorted(candidates[i], key=lambda j: j in owners):
            if j in visited:
                continue
            visited.add(j)
            if j not in owners or assign(owners[j], visited):
                owners[j] = i
                return True
        return False

    # Process constrained rows first. Ties preserve file order.
    for i in sorted(candidates, key=lambda i: len(candidates[i])):
        assign(i, set())
    return {i: j for j, i in owners.items()}


def ratio(a, b):
    return a / b if b else 0.0


def summary(counts):
    tp, ng, np = counts["tp"], counts["gold_count"], counts["pred_count"]
    result = dict(
        counts,
        precision=ratio(tp, np),
        recall=ratio(tp, ng),
        exact_row_acc=ratio(counts["exact_count"], ng),
    )
    for field, metric in METRICS.items():
        result[metric] = ratio(counts[field + "_correct"], ng)
    for key, count in [("exact_row", counts["exact_count"])] + [
        (f, counts[f + "_correct"]) for f in FIELDS
    ]:
        result[key + "_precision"] = ratio(count, np)
        result[key + "_recall"] = ratio(count, ng)
    return result


def evaluate(gold, predictions, method, version="unversioned"):
    check_gold(gold)
    scopes = {(g["site_id"], g["url"].split("#")[0], text(g["section_name"])) for g in gold}
    included, excluded = [], []
    splits = {g["site_id"]: g["split"] for g in gold}
    for row in predictions:
        if (row["site_id"], row["url"].split("#")[0], text(row["section_name"])) not in scopes:
            excluded.append(row)
            continue
        if row["split"] != splits[row["site_id"]]:
            raise ValueError("Выборка предсказания не совпадает с эталоном")
        place(row)  # validate locator before matching
        included.append(row)
    by_site, errors = [], []
    for site in sorted(splits):
        gs = [g for g in gold if g["site_id"] == site]
        ps = [p for p in included if p["site_id"] == site]
        matches = match_rows(gs, ps)
        counts = dict(
            tp=len(matches),
            gold_count=len(gs),
            pred_count=len(ps),
            exact_count=0,
            **{f + "_correct": 0 for f in FIELDS},
        )

        def error(g, p, kind):
            base = g or p
            errors.append(
                dict(
                    error_id=f"{method}-{len(errors) + 1:04d}",
                    site_id=site,
                    url=base["url"],
                    row_order=base["row_order"],
                    method=method,
                    error_type=kind,
                    raw_text=base.get("raw_text", ""),
                    gold_answer=json.dumps(g, ensure_ascii=False) if g else "",
                    method_answer=json.dumps(p, ensure_ascii=False) if p else "",
                    root_cause="",
                    import_impact="",
                    review_status="pending",
                    parser_version=version,
                )
            )

        for i, g in enumerate(gs):
            if i not in matches:
                error(g, None, "missed_row")
                continue
            p = ps[matches[i]]
            correct = {}
            for f in FIELDS:
                try:
                    correct[f] = (
                        (number(g.get(f)) == number(p.get(f)))
                        if f in {"amount", "amount_max"}
                        else text(g.get(f)) == text(p.get(f))
                    )
                except ValueError:
                    correct[f] = False
                counts[f + "_correct"] += int(correct[f])
            exact = all(correct.values()) and not set(validate(p)).difference({"suspicious_amount"})
            counts["exact_count"] += int(exact)
            if not exact:
                error(g, p, ",".join(f for f in FIELDS if not correct[f]) or "validation")
        for j, p in enumerate(ps):
            if j not in matches.values():
                error(None, p, "extra_or_duplicate_row")
        row = summary(counts)
        row.update(
            method=method,
            site_id=site,
            split=splits[site],
            rows_count=len(gs),
            parser_version=version,
            site_success=(row["recall"] >= 0.8 and row["precision"] >= 0.9),
        )
        by_site.append(row)
    summaries = []
    for split in ["train", "holdout"]:
        rows = [r for r in by_site if r["split"] == split]
        if not rows:
            continue
        keys = ["tp", "gold_count", "pred_count", "exact_count"] + [f + "_correct" for f in FIELDS]
        result = summary({k: sum(r[k] for r in rows) for k in keys})
        result.update(
            method=method,
            split=split,
            parser_version=version,
            sites=len(rows),
            parsed_sites_share=sum(r["site_success"] for r in rows) / len(rows),
        )
        for k in [
            "precision",
            "recall",
            "exact_row_acc",
            *METRICS.values(),
            *[f + "_" + m for f in ["exact_row", *FIELDS] for m in ["precision", "recall"]],
        ]:
            result["macro_" + k] = sum(r[k] for r in rows) / len(rows)
        summaries.append(result)
    return by_site, summaries, errors, excluded

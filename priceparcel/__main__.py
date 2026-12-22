import argparse
import hashlib
import json
import math
import random
from pathlib import Path
from .evaluation import read_csv, write_csv, evaluate, check_gold, identity, place, FIELDS, REQUIRED

p = argparse.ArgumentParser(description="Price Parcel: оценка и подготовка независимой сверки")
s = p.add_subparsers(dest="command", required=True)
e = s.add_parser("evaluate")
e.add_argument("--gold", required=True)
e.add_argument(
    "--prediction", action="append", required=True, help="method=path.csv; передать оба метода"
)
e.add_argument("--version", action="append", default=[], help="method=version")
e.add_argument("--out", default="data")
r = s.add_parser("review-sample")
r.add_argument("--gold", required=True)
r.add_argument("--out", default="data/review")
r.add_argument("--seed", type=int, default=20261209)
c = s.add_parser("compare-reviews")
c.add_argument("--folder", required=True)
a = p.parse_args()
if a.command == "compare-reviews":
    from .review import compare_reviews

    print(f"Расхождений: {compare_reviews(a.folder)}; решения нужно заполнить вручную.")
    raise SystemExit(0)
gold = read_csv(a.gold)
check_gold(gold)
out = Path(a.out)
out.mkdir(parents=True, exist_ok=True)
protected = (
    ["review_coord.csv", "review_u05.csv", "sample_manifest.json"]
    if a.command == "review-sample"
    else [
        "metrics_by_site.csv",
        "metrics_summary.csv",
        "errors_catalog.csv",
        "evaluation_manifest.json",
    ]
)
if any((out / name).exists() for name in protected):
    p.error("Выходные файлы уже существуют. Выберите новую папку --out, чтобы сохранить историю.")
if a.command == "review-sample":
    sample = random.Random(a.seed).sample(gold, math.ceil(len(gold) * 0.25))
    ordinals = {}
    counts = {}
    for g in gold:
        loc = place(g)
        counts[loc] = counts.get(loc, 0) + 1
        ordinals[identity(g)] = counts[loc]
    # Blind forms do not contain existing field values or labeled_by.
    rows = [
        dict(
            row_key=hashlib.sha256(
                json.dumps(identity(g), ensure_ascii=False).encode()
            ).hexdigest(),
            **{
                k: g[k]
                for k in ["site_id", "split", "url", "section_name", "row_order", "raw_text"]
            },
            variant_order=ordinals[identity(g)],
            variant_count=counts[place(g)],
            **{k: "" for k in FIELDS},
            reviewer="",
            checked="",
        )
        for g in sample
    ]
    columns = list(rows[0])
    for name in ["review_coord.csv", "review_u05.csv"]:
        write_csv(out / name, rows, columns)
    (out / "sample_manifest.json").write_text(
        json.dumps(
            dict(
                seed=a.seed,
                total=len(gold),
                sample=len(rows),
                gold_sha256=hashlib.sha256(Path(a.gold).read_bytes()).hexdigest(),
                row_keys=[r["row_key"] for r in rows],
            ),
            ensure_ascii=False,
            indent=2,
        )
    )
    print(f"Подготовлены независимые формы: {len(rows)} из {len(gold)}. Они ещё не заполнены.")
else:
    versions = dict(v.split("=", 1) for v in a.version)
    metrics, aggregates, errors, exclusions = [], [], [], []
    methods = set()
    for item in a.prediction:
        method, path = item.split("=", 1)
        if method in methods:
            p.error("Метод задан дважды")
        methods.add(method)
        m, summ, err, ex = evaluate(
            gold, read_csv(path), method, versions.get(method, "unversioned")
        )
        metrics += m
        aggregates += summ
        errors += err
        exclusions += [dict(row, method=method) for row in ex]
    write_csv(out / "metrics_by_site.csv", metrics, list(metrics[0]))
    write_csv(out / "metrics_summary.csv", aggregates, list(aggregates[0]))
    error_fields = [
        "error_id",
        "site_id",
        "url",
        "row_order",
        "method",
        "error_type",
        "raw_text",
        "gold_answer",
        "method_answer",
        "root_cause",
        "import_impact",
        "review_status",
        "parser_version",
    ]
    write_csv(out / "errors_catalog.csv", errors, error_fields)
    write_csv(
        out / "excluded_predictions.csv",
        exclusions,
        ["method", *REQUIRED, "amount_max", "raw_text"],
    )
    manifest = dict(
        gold_sha256=hashlib.sha256(Path(a.gold).read_bytes()).hexdigest(),
        predictions={
            item.split("=", 1)[0]: hashlib.sha256(
                Path(item.split("=", 1)[1]).read_bytes()
            ).hexdigest()
            for item in a.prediction
        },
        matching="same site, URL, section, row_order; service similarity >= 0.6; maximum cardinality; price ignored",
        site_success="recall >= 0.8 and precision >= 0.9 (working criterion, not import approval)",
        field_denominator="precision uses predictions, recall uses reference rows, missed fields are wrong",
        methods=sorted(methods),
        gold_rows=len(gold),
        excluded=len(exclusions),
        warning="One annotated site/section is not a final independent evaluation. Error reasons require human review.",
    )
    (out / "evaluation_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2)
    )
    print(f"Оценены методы: {sorted(methods)}; эталон: {len(gold)}; ошибок: {len(errors)}")

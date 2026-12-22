"""Сравнение состава train у A, B и эталона без подмены названий разделов."""

import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path


def read_train(path):
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        rows = []
        for row in reader:
            if row["split"] == "train":
                rows.append(row)
    return reader.fieldnames, rows


def write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def key(row):
    return row["site_id"], row["url"], row["section_name"]


def counts(rows):
    return Counter(key(row) for row in rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--a", type=Path, required=True)
    parser.add_argument("--b", type=Path, required=True)
    parser.add_argument("--gold", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    a_fields, a = read_train(args.a)
    b_fields, b = read_train(args.b)
    gold_fields, gold = read_train(args.gold)
    ac, bc, gc = counts(a), counts(b), counts(gold)
    common = set(ac) & set(bc) & set(gc)

    args.out.mkdir(parents=True, exist_ok=False)
    coverage = []
    for section in sorted(set(ac) | set(bc) | set(gc)):
        site, url, name = section
        coverage.append({
            "site_id": site, "url": url, "section_name": name,
            "a_offers": ac[section], "b_offers": bc[section], "gold_offers": gc[section],
            "scope": "common_all" if section in common else
                     "methods_only" if section in ac and section in bc else
                     "gold_only" if section in gc and section not in ac and section not in bc
                     else "different_method_scope",
        })
    write_csv(args.out / "section_coverage.csv", list(coverage[0]), coverage)

    common_gold = [r for r in gold if key(r) in common]
    common_a = [r for r in a if key(r) in common]
    common_b = [r for r in b if key(r) in common]
    write_csv(args.out / "common_gold.csv", gold_fields, common_gold)
    write_csv(args.out / "common_a.csv", a_fields, common_a)
    write_csv(args.out / "common_b.csv", b_fields, common_b)
    report = {
        "split": "train",
        "a_sections": len(ac), "a_offers": len(a),
        "b_sections": len(bc), "b_offers": len(b),
        "same_a_b_section_keys": set(ac) == set(bc),
        "gold_sections": len(gc), "gold_offers": len(gold),
        "gold_annotation_status": dict(Counter(r["annotation_status"] for r in gold)),
        "common_sections": len(common), "common_a_offers": len(common_a),
        "common_b_offers": len(common_b), "common_gold_offers": len(common_gold),
        "common_gold_annotation_status": dict(Counter(r["annotation_status"] for r in common_gold)),
        "a_outside_common": len(a) - len(common_a),
        "gold_outside_common": len(gold) - len(common_gold),
        "input_sha256": {
            "a": hashlib.sha256(args.a.read_bytes()).hexdigest(),
            "b": hashlib.sha256(args.b.read_bytes()).hexdigest(),
            "gold_snapshot": hashlib.sha256(args.gold.read_bytes()).hexdigest(),
        },
    }
    (args.out / "scope_summary.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

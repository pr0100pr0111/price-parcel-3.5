"""Combine signed whole sections, generate blind checks, reconcile with primary labels."""

import sys, subprocess, json, math, shutil, tempfile, random
from pathlib import Path
from .archive import digest, pages, read, write_csv, GOLD, PREFIX, section, raw
from .evaluation import FIELDS, check_gold, identity, place, text, number, validate
from .report import compare
from .review import compare_reviews

ROOT = Path("review")


def key(r):
    return digest(json.dumps(identity(r), ensure_ascii=False).encode())


def human(s):
    if not s.strip() or any(
        v in text(s) for v in ("draft", "черновик", "assistant", "ai_draft", "авторазмет")
    ):
        raise ValueError("Укажите реального разметчика после проверки каждой строки")


def check_coverage(rows):
    check_gold(rows)
    refs = {(p["url"], p["site_id"], p["split"], p["section_name"]): p for p in pages()}
    counts = {}
    for r in rows:
        human(r["labeled_by"])
        pos = tuple(r[k] for k in ("url", "site_id", "split", "section_name"))
        if pos not in refs:
            raise ValueError("Источник или раздел не совпадает с реестром")
        counts.setdefault(pos, set()).add(int(r["row_order"]))
    for pos, indices in counts.items():
        p = refs[pos]
        if indices != set(range(1, p["rows"] + 1)):
            raise ValueError("Есть непроверенные строки: " + p["page_id"])
        originals = [raw(n) for n in section(p)[1]]
        for x in rows:
            if x["url"] == p["url"] and x["raw_text"] != originals[int(x["row_order"]) - 1]:
                raise ValueError("Изменился исходный текст: " + p["page_id"])
    if len(rows) < 120 or len(counts) < 20 or len({r["site_id"] for r in rows}) < 12:
        raise ValueError(
            f"Нужно 120 предложений, 20 полных страниц и 12 сайтов. Сейчас {len(rows)} предложений и {len(counts)} страниц."
        )
    if {r["split"] for r in rows} != {"train", "holdout"}:
        raise ValueError("Нужны обе выборки")


def prepare():
    rows = []
    for f in sorted((ROOT / "inbox").glob("*.csv")):
        rows.extend(read(f, GOLD))
    if not rows:
        raise ValueError("Сначала положите проверенные CSV в review/inbox/")
    check_coverage(rows)
    rows.sort(key=place)  # Stable within the source row. Preserve variant order.
    d = ROOT / "audit"
    if d.exists():
        raise ValueError("Архивируйте прежнюю папку review/audit перед новым раундом")
    d.mkdir()
    write_csv(d / "primary.csv", rows, GOLD)
    subprocess.run(
        [
            sys.executable,
            "-m",
            "priceparcel",
            "review-sample",
            "--gold",
            str(d / "primary.csv"),
            "--out",
            str(d),
        ],
        check=True,
    )


def same(f, a, b):
    return number(a) == number(b) if f in ("amount", "amount_max") else text(a) == text(b)


def audit(d):
    info = json.loads((d / "sample_manifest.json").read_text(encoding="utf-8"))
    original = d / "primary.csv"
    if info["gold_sha256"] != digest(original.read_bytes()):
        raise ValueError("Первичная разметка изменилась")
    rows = read(original, GOLD)
    check_coverage(rows)
    lookup = {key(r): r for r in rows}
    keys = info["row_keys"]
    expected = random.Random(20261209).sample(rows, math.ceil(len(rows) * 0.25))
    if keys != [key(row) for row in expected]:
        raise ValueError("Изменена контрольная подвыборка")
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for file in ("review_coord.csv", "review_u05.csv", "sample_manifest.json"):
            shutil.copyfile(d / file, tmp / file)
        compare_reviews(tmp)
        forms = [
            {keyrow["row_key"]: keyrow for keyrow in read(tmp / name)}
            for name in ("review_coord.csv", "review_u05.csv")
        ]
        differences = []
        for k in keys:
            g = lookup[k]
            left, right = (form[k] for form in forms)
            if text(left["reviewer"]) == text(right["reviewer"]):
                raise ValueError("Нужны два разных проверяющих")
            for r in (left, right):
                human(r["reviewer"])
                if set(validate(r)) - {"suspicious_amount"} or any(
                    r[x] != g[x] for x in [*PREFIX, "raw_text"]
                ):
                    raise ValueError("Проверьте форму: " + k)
            for field in FIELDS:
                if all(same(field, g[field], other[field]) for other in (left, right)):
                    continue
                differences.append(
                    dict(
                        row_key=k,
                        site_id=g["site_id"],
                        row_order=g["row_order"],
                        raw_text=g["raw_text"],
                        field=field,
                        primary=g[field],
                        left=left[field],
                        right=right[field],
                        final_value="",
                        resolution_reason="",
                    )
                )
        shutil.copyfile(tmp / "agreement.json", d / "agreement.json")
    if differences:
        f = d / "decisions.csv"
        if not f.exists():
            write_csv(f, differences, list(differences[0]))
            raise ValueError(
                f"Обсудите {len(differences)} расхождений, впишите final_value и resolution_reason в {f} и повторите команду"
            )
        decisions = read(f, list(differences[0]))
        if len(decisions) != len(differences):
            raise ValueError("Число решений изменено")
        for initial, item in zip(differences, decisions):
            if (
                any(
                    item[k] != v
                    for k, v in initial.items()
                    if k not in ("resolution_reason", "final_value")
                )
                or not item["resolution_reason"].strip()
            ):
                raise ValueError("Заполните решения и причины, сохранив исходные значения")
            lookup[item["row_key"]][item["field"]] = item["final_value"]
    check_coverage(rows)
    return rows


def finalize():
    rows = audit(ROOT / "audit")
    dest = Path("data/confirmed")
    if dest.exists():
        raise ValueError("Сохраните предыдущую оценку и переименуйте data/confirmed")
    with tempfile.TemporaryDirectory(dir="data") as tmp:
        path = Path(tmp) / "confirmed"
        write_csv(path / "gold_standard.csv", rows, GOLD)
        compare(path / "gold_standard.csv", path, confirmed=True)
        path.rename(dest)
    print("Подтверждённая оценка сохранена в data/confirmed")


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["prepare"]:
            prepare()
        elif sys.argv[1:] == ["finalize"]:
            finalize()
        else:
            raise ValueError("prepare или finalize")
    except ValueError as exc:
        raise SystemExit(str(exc))

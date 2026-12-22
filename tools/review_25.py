"""Полный цикл независимой сверки 25%.

Команды:
  python tools/review_25.py check
  python tools/review_25.py prepare
  python tools/review_25.py lookup data/review-final-v1
  python tools/review_25.py compare data/review-final-v1
  python tools/review_25.py verify data/review-final-v1

prepare снимает data/review-source-v1.csv, вызывает review-sample (ceil 25%) и
делает две слепые формы. lookup подсказывает HTML и раздел к каждой строке.
compare вызывает compare-reviews и делает журнал расхождений.
verify запускает check-review-completion по итоговому эталону.
--evaluator нужен, если priceparcel лежит в отдельном снимке координатора.
"""
import argparse
import csv
import hashlib
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GOLD = ROOT / "data/gold_standard.csv"
if not GOLD.is_file():
    GOLD = ROOT / "reports/coordinator_delivery/review_source_candidate_438.csv"
SNAPSHOT = ROOT / "data/review-source-v1.csv"
SAMPLE = ROOT / "data/review-final-v1"
SOURCES = ROOT / "data/evaluation_sources.csv"
if not SOURCES.is_file():
    SOURCES = ROOT / "handover/u05_coordinator/evaluation_sources.csv"
SECTIONS = ROOT / "data/sections.csv"
if not SECTIONS.is_file():
    SECTIONS = ROOT / "handover/u05_coordinator/sections.csv"
LABELERS = {"u01", "u02", "u03", "u04", "u05"}


def read_csv(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def unconfirmed(gold):
    return [r for r in gold
            if r["annotation_status"] != "confirmed" or r["labeled_by"] not in LABELERS]


def run_priceparcel(args, evaluator):
    args = list(args)
    for index, value in enumerate(args[:-1]):
        if value in {'--gold','--out','--folder','--source-gold'}:
            args[index+1] = str(Path(args[index+1]).expanduser().resolve())
    env = dict(os.environ)
    old = env.get('PYTHONPATH', '')
    env['PYTHONPATH'] = str(Path(evaluator or ROOT).resolve()) + (os.pathsep + old if old else '')
    with tempfile.TemporaryDirectory(prefix='priceparcel-review-') as cwd:
        return subprocess.run([sys.executable,'-m','priceparcel']+args,cwd=cwd,env=env).returncode


def cmd_check(args):
    gold = read_csv(args.gold)
    bad = unconfirmed(gold)
    print("строк:", len(gold), "| confirmed:", len(gold) - len(bad), "| не подтверждено:", len(bad))
    if bad:
        print("Снимок делать нельзя. Сначала подтвердить:")
        for r in bad[:20]:
            print("  %s | %s | строка %s | %s" % (
                r["site_id"], r["section_name"][:40], r["row_order"], r["service_name"][:40]))
        if len(bad) > 20:
            print("  ... ещё", len(bad) - 20)
        return 1
    print("Все строки подтверждены. Дальше: python tools/review_25.py prepare")
    return 0


def cmd_prepare(args):
    gold_path = Path(args.gold)
    gold = read_csv(gold_path)
    bad = unconfirmed(gold)
    if bad:
        print("Нельзя: не подтверждено строк:", len(bad))
        return 1
    data = gold_path.read_bytes()
    snapshot = Path(args.snapshot)
    if snapshot.exists():
        if snapshot.read_bytes() != data:
            print("Снимок уже есть и отличается от текущего эталона:", snapshot)
            print("Сверка идёт с зафиксированной версией, новый снимок не делаем.")
            return 1
        print("Снимок уже есть и совпадает:", snapshot)
    else:
        snapshot.parent.mkdir(parents=True, exist_ok=True)
        snapshot.write_bytes(data)
        print("Снимок эталона сохранён:", snapshot)
        print("sha256:", hashlib.sha256(data).hexdigest())
    out = Path(args.out)
    if (out / "sample_manifest.json").exists():
        import json
        manifest = json.loads((out/'sample_manifest.json').read_text(encoding='utf-8'))
        if manifest.get('gold_sha256') != hashlib.sha256(data).hexdigest() or any(not (out/name).is_file() for name in ['review_coord.csv','review_u05.csv']):
            print('Existing sample is stale or incomplete; choose a new output directory.')
            return 1
        print("Выборка уже есть:", out)
        return 0
    code = run_priceparcel(
        ["review-sample", "--gold", str(snapshot), "--out", str(out)], args.evaluator)
    if code == 0:
        print("Формы не заполнены. Заполнять их должны два разных человека.")
        print("Подсказка по HTML: python tools/review_25.py lookup", out)
    return code


def cmd_lookup(args):
    folder = Path(args.folder)
    form = None
    for name in ("review_u05.csv", "review_coord.csv"):
        path = folder / name
        if path.exists():
            form = read_csv(path)
            break
    if not form:
        print("Нет формы review_u05.csv или review_coord.csv в", folder)
        return 1
    pages = {}
    for r in read_csv(args.sources):
        url = r["url"].rstrip("/")
        if r.get("archive_path"):
            pages[(r["site_id"], url)] = r
    locators = {}
    for s in read_csv(args.sections):
        locators[(s["site_id"], s["url"].rstrip("/"), s["section_name"])] = s.get("section_locator", "")
    root = Path(args.archive_root).expanduser().resolve() if args.archive_root else None
    rows = []
    miss_page = miss_section = 0
    for r in form:
        key_url = (r["site_id"], r["url"].rstrip("/"))
        page = pages.get(key_url)
        archive_path = page.get("archive_path", "") if page else ""
        if not archive_path:
            miss_page += 1
        locator = locators.get((r["site_id"], r["url"].rstrip("/"), r["section_name"]), "")
        if not locator:
            miss_section += 1
        html_path = str((root / archive_path).resolve()) if root and archive_path else archive_path
        rows.append({
            "row_key": r["row_key"], "site_id": r["site_id"], "url": r["url"],
            "section_name": r["section_name"], "row_order": r["row_order"],
            "raw_text": r["raw_text"], "html_path": html_path,
            "section_locator": locator,
        })
    rows.sort(key=lambda r: (r["site_id"], r["url"], r["section_name"],
                             int(r["row_order"]) if r["row_order"].isdigit() else 0))
    dest = folder / "lookup.csv"
    with dest.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print("строк в выборке:", len(rows), "| страниц:", len({(r["site_id"], r["url"]) for r in rows}))
    print("записан", dest)
    if miss_page:
        print("нет archive_path в sources для строк:", miss_page)
    if miss_section:
        print("нет section_locator в sections для строк:", miss_section)
    return 0


def cmd_compare(args):
    folder = Path(args.folder)
    code = run_priceparcel(["compare-reviews", "--folder", str(folder)], args.evaluator)
    pending = folder / "reconciliation_pending.csv"
    if pending.exists():
        rows = read_csv(pending)
        todo = [r for r in rows if not r.get("resolution_reason", "").strip()]
        print("Расхождений в журнале:", len(rows), "| без причины:", len(todo))
        print("Заполнить final_value и resolution_reason: ", pending)
    return code


def cmd_verify(args):
    folder = Path(args.folder)
    target = Path(args.out)
    if target.exists():
        print("Файл отчёта уже существует:", target)
        return 1
    code = run_priceparcel([
        "check-review-completion", "--folder", str(folder),
        "--source-gold", str(args.snapshot), "--gold", str(args.gold),
        "--out", str(target)], args.evaluator)
    if code == 0:
        print("Итоговый эталон согласован с формой и журналом решений.")
        print("Фактическое участие людей подтверждает координатор.")
    return code


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("check", "prepare"):
        q = sub.add_parser(name)
        q.add_argument("--gold", default=str(GOLD))
        q.add_argument("--snapshot", default=str(SNAPSHOT))
        q.add_argument("--out", default=str(SAMPLE))
        q.add_argument("--evaluator")
    q = sub.add_parser("lookup")
    q.add_argument("folder")
    q.add_argument("--sources", default=str(SOURCES))
    q.add_argument("--sections", default=str(SECTIONS))
    q.add_argument("--archive-root", help="распакованный архив, если нужен полный путь к HTML")
    for name in ("compare", "verify"):
        q = sub.add_parser(name)
        q.add_argument("folder")
        q.add_argument("--evaluator")
        if name == "verify":
            q.add_argument("--gold", default=str(GOLD))
            q.add_argument("--snapshot", default=str(SNAPSHOT))
            q.add_argument("--out", default=str(ROOT / "reports" / "review-final-v1.json"))
    args = p.parse_args()
    if args.cmd == "check":
        return cmd_check(args)
    if args.cmd == "prepare":
        return cmd_prepare(args)
    if args.cmd == "lookup":
        return cmd_lookup(args)
    if args.cmd == "compare":
        return cmd_compare(args)
    return cmd_verify(args)


if __name__ == "__main__":
    raise SystemExit(main())

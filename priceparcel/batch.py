"""Page-level, resumable offline extraction. The parent is the only SQLite writer."""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing, nullcontext
from pathlib import Path
import sqlite3
import os
from .archive import CONFIG, PRED, digest, pages, section, write_csv
from .offers import extract
from .evaluation import validate


def run_id():
    paths = [CONFIG] + [
        p
        for folder in ("Parcel_A", "parser_B", "priceparcel")
        for p in sorted(Path(folder).glob("*.py"))
    ]
    return digest(b"\0".join(p.read_bytes().replace(b"\r\n", b"\n") for p in paths))


def parse_page(p):
    try:
        box, nodes = section(p)
        outputs = {m: list(extract(p, box, nodes, m)) for m in "AB"}
        for rows in outputs.values():
            for r in rows:
                issues = set(validate(r)) - {"suspicious_amount"}
                if issues or set(r) != set(PRED):
                    raise ValueError(f"{r['site_id']} #{r['row_order']}: {issues}")
        return outputs, ""
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"


def run(folder, workers=1, limit=None, crash=None):
    batch = pages()[:limit]
    if not batch or workers < 1:
        raise ValueError("Некорректный объём или число процессов")
    folder.mkdir(exist_ok=True, parents=True)
    version = run_id()
    found = {}
    for p in batch:
        if digest(Path(p["archive_path"]).read_bytes()) != p["sha256"]:
            raise ValueError("Изменился исходник " + p["page_id"])
    with closing(sqlite3.connect(folder / "pages.sqlite3")) as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS progress (version TEXT,id TEXT,results TEXT,error TEXT,PRIMARY KEY(version,id))"
        )
        for key, data in db.execute(
            "SELECT id,results FROM progress WHERE version=? AND error=''", (version,)
        ):
            found[key] = json.loads(data)
        queue = [p for p in batch if p["page_id"] not in found]
        errors = {}
        ctx = ProcessPoolExecutor(workers) if workers > 1 and queue else nullcontext()
        with ctx as pool:
            it = pool.map(parse_page, queue) if pool else map(parse_page, queue)
            for i, (p, (data, error)) in enumerate(zip(queue, it), 1):
                key = p["page_id"]
                with db:
                    db.execute(
                        "INSERT OR REPLACE INTO progress VALUES (?,?,?,?)",
                        (version, key, json.dumps(data, ensure_ascii=False), error),
                    )
                    if crash and i == crash:
                        # Intentionally kill only this test subprocess during an uncommitted page.
                        if pool:
                            pool.shutdown(wait=True, cancel_futures=True)
                        os._exit(79)
                if error:
                    errors[key] = error
                else:
                    found[key] = data
        if errors:
            raise RuntimeError(errors)
    for m in "AB":
        path = folder / f"predictions_{m.lower()}.csv"
        temp = path.with_suffix(".tmp")
        write_csv(temp, [r for p in batch for r in found[p["page_id"]][m]], PRED)
        temp.replace(path)
    print(f"{len(batch)} pages, {len(queue)} processed, {len(batch) - len(queue)} restored.")
    return len(queue)


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--out", type=Path, default=Path("work/batch"))
    a.add_argument("--workers", type=int, default=1)
    a.add_argument("--limit", type=int)
    a.add_argument("--simulate-crash", type=int, help=argparse.SUPPRESS)
    args = a.parse_args()
    run(args.out, args.workers, args.limit, args.simulate_crash)

"""Возобновляемый последовательный или параллельный разбор HTML-архива."""

import argparse
import csv
import hashlib
from fcntl import LOCK_EX, LOCK_NB, flock
import json
import os
import sqlite3
import sys
import tempfile
from functools import lru_cache, partial
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import closing
from itertools import islice
from pathlib import Path

from soupsieve import SelectorSyntaxError

from . import canonical, parse_tables


def event(kind, **fields):
    print(json.dumps({"event": kind, **fields}, ensure_ascii=False), file=sys.stderr, flush=True)


def digest(content):
    return hashlib.sha256(content).hexdigest()


external_a = lru_cache(maxsize=1)(canonical.external_a)


def parse_page(job, a_snapshot=None):
    index, (path, url, site, split, section, locator, footnote, expected_hash) = job
    try:
        html = path.read_bytes()
        content_hash = digest(html)
        if expected_hash and content_hash != expected_hash:
            raise ValueError("SHA-256 HTML не совпадает с манифестом")
        if a_snapshot is None:
            rows = list(parse_tables.parse_prices(
                html, url, site_id=site, split=split, section_name=section,
                locator=locator, footnote=footnote,
            ))
        else:
            parser_a = external_a(a_snapshot)
            records = parser_a.parse_html(
                html, site, split, url, section, locator=locator, explicit_note=footnote,
            )
            rows = [tuple(row[field] for field in parse_tables.FIELDS) for row in records]
        return index, content_hash, rows, ""
    except (OSError, ValueError, LookupError, TypeError, ArithmeticError, SelectorSyntaxError) as error:
        return index, "", [], f"{type(error).__name__}: {error}"


def pending_jobs(checkpoint, pages):
    for index, page in enumerate(pages):
        cached = checkpoint.execute(
            "SELECT content_hash FROM pages WHERE position = ?", (index,)
        ).fetchone()
        if cached is not None:
            try:
                unchanged = digest(page[0].read_bytes()) == cached[0]
            except OSError:
                unchanged = False
            if unchanged:
                event("reused", position=index, url=page[1])
                continue
            with checkpoint:
                checkpoint.execute("DELETE FROM pages WHERE position = ?", (index,))
        yield index, page


def register_measurement_pids(pool=None):
    """Publish only this run's known PIDs; no system-wide process enumeration."""
    filename = os.environ.get('PRICEPARCEL_PID_FILE')
    if not filename:
        return
    from multiprocessing import resource_tracker, forkserver
    pids = {os.getpid()}
    if pool is not None:
        pids.update(pool._processes)
    for value in (resource_tracker._resource_tracker._pid, forkserver._forkserver._forkserver_pid):
        if value:
            pids.add(value)
    target = Path(filename)
    temporary = target.with_suffix('.tmp')
    temporary.write_text(json.dumps({'pids': sorted(pids)}))
    temporary.replace(target)


def results(jobs, workers, a_snapshot):
    register_measurement_pids()
    parse = partial(parse_page, a_snapshot=a_snapshot)
    if workers == 1:
        yield from map(parse, jobs)
        return
    with ProcessPoolExecutor(max_workers=workers) as pool:
        while batch := list(islice(jobs, workers * 2)):
            futures = [pool.submit(parse, job) for job in batch]
            register_measurement_pids(pool)
            for future in as_completed(futures):
                yield future.result()


def export(checkpoint, output):
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="", dir=output.parent, delete=False,
        ) as stream:
            temporary = Path(stream.name)
            writer = csv.writer(stream)
            writer.writerow(parse_tables.FIELDS)
            for (payload,) in checkpoint.execute("SELECT payload FROM pages ORDER BY position"):
                writer.writerows(json.loads(payload))
        temporary.replace(output)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def initialize(checkpoint, pages, a_snapshot, version):
    base = Path(__file__).resolve().parents[1]
    paths = [Path(__file__), Path(canonical.__file__), Path(parse_tables.__file__),
             base / "Parcel_A/normalization.py"]
    if a_snapshot is not None:
        paths.extend(sorted((a_snapshot / "Parcel_A").glob("*.py")))
    code_hashes = [(path.name, digest(path.read_bytes())) for path in paths]
    signature = digest(json.dumps(
        (version, code_hashes, pages), default=str, sort_keys=True,
    ).encode())
    with checkpoint:
        checkpoint.execute("CREATE TABLE IF NOT EXISTS metadata (signature TEXT PRIMARY KEY)")
        checkpoint.execute("""CREATE TABLE IF NOT EXISTS pages (
            position INTEGER PRIMARY KEY, content_hash TEXT NOT NULL, payload TEXT NOT NULL
        )""")
        saved = checkpoint.execute("SELECT signature FROM metadata").fetchone()
        if saved is not None and saved[0] != signature:
            raise ValueError("Контрольная точка от других входов или кода. Укажите новый --state.")
        checkpoint.execute("INSERT OR IGNORE INTO metadata VALUES (?)", (signature,))


def run(args, parser):
    if args.canonical:
        pages = canonical.load_pages(args.canonical, args.archive_root, args.split, args.limit)
    else:
        pages = list(parse_tables.archive_pages(args, parser))
    version = external_a(args.a_snapshot).VERSION if args.a_snapshot else parse_tables.PARSER_VERSION
    if args.pilot:
        # A и Б используют одинаковый ключ. Пилот уточняет локатор для того же HTML.
        sections = {(page[2], page[1], page[4]): page for page in pages}
        if len(sections) != len(pages):
            raise ValueError("Манифест содержит дубли по сайту, URL и разделу")
        for page in parse_tables.pilot_pages(args.pilot):
            key = page[2], page[1], page[4]
            previous = sections.get(key)
            if previous is not None and previous[-1] != page[-1]:
                raise ValueError(f"Разные версии HTML одного раздела: {key}")
            sections[key] = page
        pages = list(sections.values())
    if not pages:
        raise ValueError("Манифест не содержит согласованных train-разделов")
    keys = [(site, url, section) for _, url, site, _, section, *_ in pages]
    if len(set(keys)) != len(keys):
        raise ValueError("Манифест содержит дубли по сайту, URL и разделу")

    errors = 0
    processed = 0
    with closing(sqlite3.connect(args.state)) as checkpoint:
        initialize(checkpoint, pages, args.a_snapshot, version)
        event("start", pages=len(pages), workers=args.workers, version=version, method="A" if args.a_snapshot else "B")
        for index, content_hash, rows, error in results(pending_jobs(checkpoint, pages), args.workers, args.a_snapshot):
            processed += 1
            if error:
                errors += 1
                event("page_error", position=index, url=pages[index][1], error=error)
                continue
            with checkpoint:
                checkpoint.execute("INSERT INTO pages VALUES (?, ?, ?)", (
                    index, content_hash, json.dumps(rows, ensure_ascii=False),
                ))
            event("saved", position=index, url=pages[index][1], rows=len(rows))
        export(checkpoint, args.output)
        complete = checkpoint.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
        payload_sizes = [len(json.loads(payload)) for (payload,) in checkpoint.execute("SELECT payload FROM pages")]
        event("finished", saved=complete, processed=processed, errors=errors, rows=sum(payload_sizes),
              empty=payload_sizes.count(0), output=str(args.output))
    return 2 if errors else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--sources", type=Path)
    source.add_argument("--canonical", type=Path)
    source.add_argument("--manifest", type=Path)
    parser.add_argument("--archive-root", type=Path)
    parser.add_argument("--split", choices=("all", "train", "holdout"))
    parser.add_argument("--limit", type=int)
    parser.add_argument("--a-snapshot", type=Path, help="Снимок A с каталогом Parcel_A")
    parser.add_argument("--pilot", type=Path, help="Дополнительные train-разделы click_s")
    parser.add_argument("--state", required=True, type=Path, help="SQLite-файл контрольных точек")
    parser.add_argument("--output", type=Path, default=Path("predictions_b.csv"))
    parser.add_argument("--workers", type=int, default=1)
    parser.set_defaults(html_file=None, url=None, site_id=None, section_name="")
    args = parser.parse_args()
    if args.canonical:
        if args.archive_root is None or args.split is None:
            parser.error("--canonical требует --archive-root и явный --split")
        args.archive_root = args.archive_root.resolve()
    elif any(value is not None for value in (args.archive_root, args.limit, args.a_snapshot, args.split)):
        parser.error("--archive-root, --limit, --a-snapshot и --split относятся к --canonical")
    else:
        args.split = "train"
    if args.limit is not None and args.limit < 1:
        parser.error("--limit должен быть положительным")
    if args.a_snapshot is not None:
        args.a_snapshot = args.a_snapshot.resolve()
        if not (args.a_snapshot / "Parcel_A/parcel.py").is_file():
            parser.error("--a-snapshot должен содержать Parcel_A/parcel.py")
    if args.pilot and not args.sources:
        parser.error("--pilot используется вместе с --sources")
    if args.workers < 1:
        parser.error("--workers должен быть положительным")
    if args.output.resolve() == args.state.resolve():
        parser.error("--output и --state должны быть разными файлами")
    try:
        # Блокировка привязана к процессу и снимается даже после SIGKILL.
        with args.state.with_name(args.state.name + ".lock").open("a") as lock:
            flock(lock, LOCK_EX | LOCK_NB)
            return run(args, parser)
    except (OSError, ValueError, csv.Error, sqlite3.Error) as error:
        event("run_error", error=str(error))
        return 1


if __name__ == "__main__":
    sys.exit(main())

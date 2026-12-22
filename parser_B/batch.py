"""Возобновляемый последовательный или параллельный разбор HTML-архива."""

import argparse
import csv
import hashlib
from fcntl import LOCK_EX, LOCK_NB, flock
import json
import sqlite3
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import closing
from itertools import islice
from pathlib import Path

from soupsieve import SelectorSyntaxError

from . import parse_tables


def event(kind, **fields):
    print(json.dumps({"event": kind, **fields}, ensure_ascii=False), file=sys.stderr, flush=True)


def digest(content):
    return hashlib.sha256(content).hexdigest()


def parse_page(job):
    index, (path, url, site, split, section, locator, footnote, expected_hash) = job
    try:
        html = path.read_bytes()
        content_hash = digest(html)
        if expected_hash and content_hash != expected_hash:
            raise ValueError("SHA-256 HTML не совпадает с манифестом")
        rows = list(parse_tables.parse_prices(
            html, url, site_id=site, split=split, section_name=section,
            locator=locator, footnote=footnote,
        ))
        return index, content_hash, rows, ""
    except (OSError, ValueError, LookupError, SelectorSyntaxError) as error:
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


def results(jobs, workers):
    if workers == 1:
        yield from map(parse_page, jobs)
        return
    with ProcessPoolExecutor(max_workers=workers) as pool:
        while batch := list(islice(jobs, workers * 2)):
            for future in as_completed([pool.submit(parse_page, job) for job in batch]):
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


def initialize(checkpoint, pages):
    base = Path(__file__).resolve().parents[1]
    code_hashes = [
        digest(path.read_bytes()) for path in (
            Path(__file__), Path(parse_tables.__file__), base / "Parcel_A/normalization.py",
        )
    ]
    signature = digest(json.dumps(
        (parse_tables.PARSER_VERSION, code_hashes, pages), default=str, sort_keys=True,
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
    pages = list(parse_tables.archive_pages(args, parser))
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
    with closing(sqlite3.connect(args.state)) as checkpoint:
        initialize(checkpoint, pages)
        event("start", pages=len(pages), workers=args.workers, version=parse_tables.PARSER_VERSION)
        for index, content_hash, rows, error in results(pending_jobs(checkpoint, pages), args.workers):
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
        event("finished", saved=complete, errors=errors, output=str(args.output))
    return 2 if errors else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--sources", type=Path)
    source.add_argument("--manifest", type=Path)
    parser.add_argument("--pilot", type=Path, help="Дополнительные train-разделы click_s")
    parser.add_argument("--state", required=True, type=Path, help="SQLite-файл контрольных точек")
    parser.add_argument("--output", type=Path, default=Path("predictions_b.csv"))
    parser.add_argument("--workers", type=int, default=1)
    parser.set_defaults(split="train", html_file=None, url=None, site_id=None, section_name="")
    args = parser.parse_args()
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

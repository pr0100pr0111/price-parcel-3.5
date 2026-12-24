"""Download source HTML from config/dataset.json and maintain a resumable archive."""

from __future__ import annotations

import argparse
import csv
import json
import sqlite3
import time
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "staging"
sys.path.insert(0, str(PROJECT_ROOT))
from priceparcel.store import connect, registry
from contextlib import closing
STATE_DB = DATA_DIR / "archive_state.sqlite3"
SOURCES_CSV = DATA_DIR / "sources.csv"
HTML_DIR = DATA_DIR / "html"
REQUEST_TIMEOUT = (15, 45)
USER_AGENT = "PriceParcelArchive/2.0 (educational research)"


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load_sites() -> tuple[str, list[dict[str, Any]]]:
    """Load and validate the dataset manifest."""
    with closing(connect()) as db:
        dataset = registry(db)

    by_site = {s["site_id"]: s for s in dataset["sites"]}
    sites = [
        {
            **by_site[p["site_id"]],
            **p,
            "section_locator": json.dumps(p["locator"], ensure_ascii=False),
            "section_status": "snapshot_only",
        }
        for p in dataset["pages"]
    ]
    ids = [site.get("page_id") for site in sites]
    urls = [site.get("url") for site in sites]
    if not sites or len(ids) != len(set(ids)) or len(urls) != len(set(urls)):
        raise ValueError("В dataset.json должны быть непустые уникальные page_id и URL.")
    if any(site.get("split") not in {"train", "holdout"} for site in sites):
        raise ValueError("Для каждого сайта split должен быть train или holdout.")
    return dataset.get("category", ""), sites


def connect_db() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(STATE_DB)
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS archive_state (
            page_id TEXT PRIMARY KEY,
            site_id TEXT NOT NULL,
            split TEXT NOT NULL,
            url TEXT NOT NULL,
            status TEXT NOT NULL,
            status_code INTEGER,
            title TEXT,
            tables INTEGER,
            rows_tr INTEGER,
            json_ld INTEGER,
            bytes INTEGER,
            collected_at TEXT,
            archive_path TEXT,
            final_url TEXT,
            content_type TEXT,
            error TEXT,
            attempts INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    connection.commit()
    return connection


def make_session() -> requests.Session:
    retry = Retry(
        total=3,
        connect=3,
        read=3,
        status=3,
        backoff_factor=1,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET"}),
        respect_retry_after_header=True,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session = requests.Session()
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.headers.update({"User-Agent": USER_AGENT})
    return session


def rows_for_manifest(
    sites: list[dict[str, Any]], state: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    rows = []
    for site in sites:
        saved = state.get(site["page_id"], {})
        rows.append(
            {
                "page_id": site["page_id"],
                "site_id": site["site_id"],
                "split": site["split"],
                "url": site["url"],
                "title": saved.get("title", ""),
                "status": saved.get("status", "pending"),
                "http_status": saved.get("status_code", ""),
                "tables": saved.get("tables", ""),
                "rows_tr": saved.get("rows_tr", ""),
                "json_ld": str(bool(saved.get("json_ld", False))),
                "bytes": saved.get("bytes", ""),
                "collected_at": saved.get("collected_at", ""),
                "owner_group": site.get("owner_group", ""),
                "owner_review_status": site.get("owner_review_status", "pending"),
                "ownership_verified": str(bool(site.get("ownership_verified", False))),
                "section_name": site.get("section_name") or "",
                "section_locator": site.get("section_locator") or "",
                "section_status": site.get("section_status", "pending_manual_review"),
                "archive_path": saved.get("archive_path", ""),
                "final_url": saved.get("final_url", ""),
                "content_type": saved.get("content_type", ""),
                "error": saved.get("error", ""),
                "notes": "",
            }
        )
    return rows


def write_sources_csv(rows: list[dict[str, Any]]) -> None:
    fields = [
        "page_id",
        "site_id",
        "split",
        "url",
        "title",
        "status",
        "http_status",
        "tables",
        "rows_tr",
        "json_ld",
        "bytes",
        "collected_at",
        "owner_group",
        "owner_review_status",
        "ownership_verified",
        "section_name",
        "section_locator",
        "section_status",
        "archive_path",
        "final_url",
        "content_type",
        "error",
        "notes",
    ]
    temp_path = SOURCES_CSV.with_suffix(".csv.tmp")
    with temp_path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    temp_path.replace(SOURCES_CSV)


def read_state(connection: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    connection.row_factory = sqlite3.Row
    result = {}
    for row in connection.execute("SELECT * FROM archive_state"):
        item = dict(row)
        item["ownership_verified"] = False
        result[item["page_id"]] = item
    return result


def update_state(
    connection: sqlite3.Connection,
    site: dict[str, Any],
    **values: Any,
) -> None:
    current = connection.execute(
        "SELECT attempts FROM archive_state WHERE page_id = ?", (site["page_id"],)
    ).fetchone()
    attempts = (current[0] if current else 0) + 1
    fields = {
        "page_id": site["page_id"],
        "site_id": site["site_id"],
        "split": site["split"],
        "url": site["url"],
        "attempts": attempts,
        **values,
    }
    columns = list(fields)
    placeholders = ", ".join("?" for _ in columns)
    updates = ", ".join(f"{column}=excluded.{column}" for column in columns if column != "page_id")
    connection.execute(
        f"INSERT INTO archive_state ({', '.join(columns)}) VALUES ({placeholders}) "
        f"ON CONFLICT(page_id) DO UPDATE SET {updates}",
        [fields[column] for column in columns],
    )
    connection.commit()


def download_site(
    session: requests.Session,
    connection: sqlite3.Connection,
    site: dict[str, Any],
    refresh: bool,
    before_request=None,
) -> bool:
    previous = connection.execute(
        "SELECT status, archive_path, url, split, bytes FROM archive_state WHERE page_id = ?",
        (site["page_id"],),
    ).fetchone()
    if (
        previous
        and previous[0] == "downloaded"
        and not refresh
        and previous[2] == site["url"]
        and previous[3] == site["split"]
    ):
        existing_path = PROJECT_ROOT / previous[1] if previous[1] else None
        if (
            existing_path
            and existing_path.is_file()
            and existing_path.stat().st_size == previous[4]
            and previous[4] > 0
        ):
            print(f"Пропуск, уже сохранено: {site['site_id']}")
            return True

    target = HTML_DIR / site["split"] / site["site_id"] / (site["page_id"] + ".html")
    relative_target = target.relative_to(PROJECT_ROOT).as_posix()
    try:
        if before_request is not None:
            before_request()
        response = session.get(site["url"], timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        if (
            not response.content.strip()
            or "html" not in response.headers.get("Content-Type", "").lower()
        ):
            raise requests.RequestException("Ответ пуст или не является HTML")
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary_target = target.with_suffix(".html.tmp")
        temporary_target.write_bytes(response.content)
        temporary_target.replace(target)
        soup = BeautifulSoup(response.content, "html.parser")
        title = soup.title.get_text(" ", strip=True) if soup.title else ""
        tables = soup.find_all("table")
        rows_tr = sum(len(table.find_all("tr")) for table in tables)
        json_ld = any(
            "ld+json" in script.get("type", "").lower() for script in soup.find_all("script")
        )
        update_state(
            connection,
            site,
            status="downloaded",
            status_code=response.status_code,
            title=title,
            tables=len(tables),
            rows_tr=rows_tr,
            json_ld=int(json_ld),
            bytes=len(response.content),
            collected_at=now_utc(),
            archive_path=relative_target,
            final_url=response.url,
            content_type=response.headers.get("Content-Type", ""),
            error="",
        )
        print(f"Сохранено {site['site_id']}: {relative_target} ({len(response.content)} байт)")
        return True
    except (requests.RequestException, OSError) as error:
        update_state(
            connection,
            site,
            status="error",
            status_code=(
                error.response.status_code
                if isinstance(error, requests.HTTPError) and error.response is not None
                else None
            ),
            error=f"{type(error).__name__}: {error}",
            collected_at=now_utc(),
        )
        print(f"Ошибка {site['site_id']} ({site['url']}): {error}")
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Архивирование HTML источников проекта.")
    parser.add_argument("--split", choices=("all", "train", "holdout"), default="all")
    parser.add_argument("--only", help="Список site_id через запятую.")
    parser.add_argument(
        "--refresh", action="store_true", help="Повторно скачать успешные страницы."
    )
    parser.add_argument(
        "--delay", type=float, default=2.0, help="Пауза между запросами в секундах."
    )
    parser.add_argument("--limit", type=int, default=3, help="Предел страниц на сайт")
    args = parser.parse_args()
    if args.delay < 0 or args.limit < 1:
        parser.error("Проверьте limit и delay")

    try:
        category, sites = load_sites()
        all_sites = list(sites)
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as error:
        raise SystemExit(f"Не удалось прочитать конфигурацию: {error}") from error

    if args.split != "all":
        sites = [site for site in sites if site["split"] == args.split]
    if args.only:
        wanted = {value.strip() for value in args.only.split(",") if value.strip()}
        unknown = wanted - {site["site_id"] for site in sites}
        if unknown:
            raise SystemExit(
                f"Неизвестные site_id для выбранной выборки: {', '.join(sorted(unknown))}"
            )
        sites = [site for site in sites if site["site_id"] in wanted]

    from collections import Counter

    counts = Counter()
    selected = []
    for site in sites:
        if counts[site["site_id"]] < args.limit:
            selected.append(site)
            counts[site["site_id"]] += 1
    sites = selected
    if not sites:
        raise SystemExit("Для выбранных фильтров источников нет.")

    HTML_DIR.mkdir(parents=True, exist_ok=True)
    connection = connect_db()
    session = make_session()
    successes = 0
    failures = 0
    last_request = None

    def wait_before_request():
        nonlocal last_request
        if last_request is not None and args.delay > 0:
            remaining = args.delay - (time.monotonic() - last_request)
            if remaining > 0:
                time.sleep(remaining)
        last_request = time.monotonic()

    try:
        for index, site in enumerate(sites, start=1):
            print(f"[{index}/{len(sites)}] {site['site_id']} ({site['split']})")
            if download_site(session, connection, site, args.refresh, wait_before_request):
                successes += 1
            else:
                failures += 1
            write_sources_csv(rows_for_manifest(all_sites, read_state(connection)))
    finally:
        session.close()
        connection.close()

    print(f"\nКатегория: {category}")
    print(f"Страниц обработано: {len(sites)}, успешно/пропущено: {successes}, ошибок: {failures}")
    print(f"Реестр: {SOURCES_CSV}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())

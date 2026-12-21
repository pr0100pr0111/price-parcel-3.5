"""Offline regression check. Run python -m collector.check_resume from the project root."""
import csv
import hashlib
import json
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import requests
from bs4 import BeautifulSoup

from . import collector

REPORTS = Path("reports")
STOP = 75


def check(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def manifest(pages):
    sources = {r["page_id"]: r for r in read(Path("data/sources.csv"))
               if r["status"] == "downloaded"}
    check(set(sources) == {p["page_id"] for p in pages}, "Page set mismatch")
    result = []
    for p in pages:
        key = p["page_id"]
        path = Path(p["archive_path"])
        src = sources[key]
        for field in ("url", "site_id", "split", "archive_path", "section_name", "sha256"):
            check(src[field] == p[field], f"{key}: {field}")
        check(digest(path) == p["sha256"] and path.stat().st_size == int(src["bytes"]), key)
        loc = p["locator"]
        check(json.loads(src["section_locator"]) == loc, key)
        soup = BeautifulSoup(path.read_text(encoding=p["encoding"]), "html.parser")
        root = soup.select(loc["root"])[loc["index"]]
        rows = root.select(loc["rows"])[loc["start"]:loc["end"]]
        check(len(rows) == p["rows"] > 0, key)
        result.append({k: src[k] for k in ("page_id", "site_id", "split", "url",
                       "section_name", "section_locator", "archive_path", "bytes", "sha256")}
                      | {"rows": len(rows), "first": rows[0].get_text(" ", strip=True),
                         "last": rows[-1].get_text(" ", strip=True)})
    return result


def worker(folder, limit):
    inputs = {p["url"]: p for p in collector.load_sites()[1]}
    calls = []

    def get(url, timeout):
        if len(calls) == limit:
            raise KeyboardInterrupt
        page = inputs[url]
        response = requests.Response()
        response.url = url
        response.status_code = 200
        response.headers["Content-Type"] = "text/html"
        response._content = Path(page["archive_path"]).read_bytes()
        calls.append(page["page_id"])
        return response

    with patch.multiple(collector, DATA_DIR=folder, STATE_DB=folder / "archive_state.sqlite3",
                        SOURCES_CSV=folder / "sources.csv", HTML_DIR=folder / "html"), \
            patch.object(requests.Session, "get", side_effect=get), \
            patch.object(sys, "argv", ["collector", "--delay", "0"]):
        try:
            code = collector.main()
        except KeyboardInterrupt:
            if limit < 0:
                raise
            code = STOP
        (folder / "calls.json").write_text(json.dumps(calls))
        return code


def run(folder, limit=-1):
    task = subprocess.run([sys.executable, "-m", "collector.check_resume", "--worker", str(folder),
                           str(limit)], stdout=subprocess.DEVNULL)
    check(task.returncode == (STOP if limit >= 0 else 0), "Unexpected collector exit")
    return json.loads((folder / "calls.json").read_text())


def snapshot(folder, expected):
    records = read(folder / "sources.csv")
    check(Counter(r["page_id"] for r in records) == Counter(expected.keys()), "Registry")
    hashes = {}
    for r in records:
        if r["status"] == "downloaded":
            path = Path(r["archive_path"])
            check(path.resolve().is_relative_to(folder) and path.stat().st_size == int(r["bytes"]), path)
            hashes[r["page_id"]] = digest(path)
    check(len(list(folder.rglob("*.html"))) == len(hashes), "Unexpected file count")
    return hashes


def main():
    pages = collector.load_sites()[1]
    rows = manifest(pages)
    expected = {p["page_id"]: p["sha256"] for p in pages}
    report = {"collector_sha256": digest(Path(collector.__file__)),
              "config_sha256": digest(collector.CONFIG_FILE), "mode": "offline HTML replay",
              "pages": len(rows), "rows": sum(r["rows"] for r in rows), "checks": []}
    with tempfile.TemporaryDirectory(prefix="resume-", dir=Path.cwd()) as temp:
        base = Path(temp) / "continuous"
        check(Counter(run(base)) == Counter(expected.keys()), "Continuous requests")
        reference = snapshot(base, expected)
        check(reference == expected, "Continuous hashes")
        for stop in (8, 16):
            folder = Path(temp) / str(stop)
            before = run(folder, stop)
            saved = snapshot(folder, expected)
            check(len(saved) == stop and saved == {k: expected[k] for k in before}, "Checkpoint")
            after = run(folder)
            check(Counter(before + after) == Counter(expected.keys()), "Duplicate or missing page")
            check(snapshot(folder, expected) == reference, "Resume hashes")
            check(not run(folder) and snapshot(folder, expected) == reference, "Repeat")
            report["checks"].append(dict(saved=stop, fetched_on_resume=len(after),
                                         duplicate_requests=0, missing=0, identical_html=True,
                                         requests_on_repeat=0))
    REPORTS.mkdir(exist_ok=True)
    with (REPORTS / "u02_manifest.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    output = json.dumps(report, indent=2)
    (REPORTS / "u02_resume.json").write_text(output + "\n", encoding="utf-8")
    print(output)


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--worker":
        folder = Path(sys.argv[2]).resolve()
        check(folder.parent.parent == Path.cwd() and folder.parent.name.startswith("resume-"),
              "Expected isolated test directory")
        sys.exit(worker(folder, int(sys.argv[3])))
    check(len(sys.argv) == 1, "Run python -m collector.check_resume")
    main()

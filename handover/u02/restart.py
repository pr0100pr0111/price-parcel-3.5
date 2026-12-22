"""Offline regression of the frozen u02 SQLite collector; no external traffic."""
import io
import json
import os
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import requests
from urllib3 import HTTPResponse, HTTPSConnectionPool

import frozen_collector as c
from audit import ROOT, dump, read, sha, verify

ROWS = read("data/selected.csv")
BY_URL = {r["url"]: r for r in ROWS}


def retries():
    attempts = []

    def reply(pool, conn, method, url, **kw):
        attempts.append(method)
        status = 503 if len(attempts) < 3 or "fail" in url else 200
        return HTTPResponse(body=io.BytesIO(b"ok"), status=status, preload_content=False,
                            connection=kw["response_conn"], pool=pool)

    with c.make_session() as session, patch.object(HTTPSConnectionPool, "_make_request", reply), \
            patch("time.sleep") as pauses:
        session.trust_env = False
        assert session.get("https://offline.invalid/retry").status_code == 200
        success = len(attempts)
        assert success == 3
        attempts.clear()
        try:
            session.get("https://offline.invalid/fail")
        except requests.exceptions.RetryError:
            assert len(attempts) == 4
        else:
            raise AssertionError("retry exhaustion")
        waits = [call.args[0] for call in pauses.call_args_list]
        assert waits == [2, 2, 4]
        return dict(transient_attempts=success, exhausted_attempts=len(attempts), backoff_seconds=waits)


def worker(folder, mode):
    c.PROJECT_ROOT = folder
    c.DATA_DIR = folder / "state"
    c.HTML_DIR = c.DATA_DIR / "html"
    c.STATE_DB = c.DATA_DIR / "state.sqlite"
    c.SOURCES_CSV = c.DATA_DIR / "sources.csv"
    log = folder / mode
    calls = []

    def get(session, url, timeout):
        row = BY_URL[url]
        if mode == "stop" and len(calls) == len(ROWS)//2:
            os._exit(75)
        with log.open("a") as out:
            print(row["page_id"], file=out)
        calls.append(url)
        if mode == "resume" and url == ROWS[len(ROWS)//2+2]["url"]:
            raise requests.Timeout("injected timeout")
        raw = (ROOT / row["archive_path"]).read_bytes()
        assert sha(raw) == row["sha256"]
        result = requests.Response()
        result._content = raw
        result.status_code = 200
        result.url = url
        result.headers["Content-Type"] = "text/html"
        return result

    # Inject exactly the selected queue, retaining unassigned outside benchmark.
    sys.argv = ["collector", "--limit", "1" if mode == "limit" else str(len(ROWS)), "--delay", "0.25"]
    with patch.object(c, "load_sites", return_value=("offline", ROWS)), \
            patch.object(requests.Session, "get", get), patch("time.sleep") as sleep:
        code = c.main()
        delays = [x.args[0] for x in sleep.call_args_list]
        assert delays == [0.25] * ((len(calls) if mode == "limit" else len(ROWS))-1)
        dump(folder / (mode+".delay"), len(delays))
        return code


def main():
    retry_test = retries()
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        phases = {}

        def run(mode, expected, code=0):
            folder = base / ("limits" if mode == "limit" else "full")
            folder.mkdir(exist_ok=True)
            result = subprocess.run([sys.executable, __file__, str(folder), mode],
                                    stdout=subprocess.DEVNULL)
            assert result.returncode == code, (mode, result.returncode)
            log = folder / mode
            ids = log.read_text().splitlines() if log.exists() else []
            assert ids == [r["page_id"] for r in expected], mode
            manifest = read(folder/"state/sources.csv")
            assert [r["url"] for r in manifest] == list(BY_URL)
            counts = Counter(r["status"] for r in manifest)
            phases[mode] = dict(exit=code, requested=ids, statuses=counts)
            if code != 75:
                phases[mode]["delay_calls"] = int((folder/(mode+".delay")).read_text())
            for row in manifest:
                if row["status"] == "downloaded":
                    raw = (folder/row["archive_path"]).read_bytes()
                    assert sha(raw) == BY_URL[row["url"]]["sha256"]
            return manifest

        first = list({r["site_id"]: r for r in reversed(ROWS)}.values())
        run("limit", [r for r in ROWS if r in first])
        half = len(ROWS)//2
        run("stop", ROWS[:half], 75)
        assert phases["stop"]["statuses"]["downloaded"] == half
        error = ROWS[half+2]
        partial = run("resume", ROWS[half:], 1)
        assert [r["url"] for r in partial if r["status"] == "error"] == [error["url"]]
        run("repair", [error])
        final = run("repeat", [])
        assert all(r["status"] == "downloaded" for r in final)
        hashes = {r["page_id"]: sha((base/"full"/r["archive_path"]).read_bytes()) for r in final}
        assert hashes == {r["page_id"]: r["sha256"] for r in ROWS}
        report = dict(mode="offline SQLite / forced process exit between URLs / mock sleep",
                      collector=sha(Path("frozen_collector.py").read_bytes()),
                      harness=sha(Path(__file__).read_bytes()), queue=sha(Path("data/selected.csv").read_bytes()),
                      retries=retry_test, delay_seconds=0.25, failed_once=error["page_id"],
                      phases=phases, identical_html=len(hashes), final_sha256=hashes)
        dump("restart.json", report)
        print({k:len(v["requested"]) for k,v in phases.items()}, len(hashes))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O")
    verify()
    if len(sys.argv) == 3:
        sys.exit(worker(Path(sys.argv[1]), sys.argv[2]))
    main()

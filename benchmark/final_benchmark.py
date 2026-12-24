"""Сопоставимые замеры и сценарии восстановления A/B на FINAL-INPUTS-1."""

import argparse
import csv
import hashlib
import json
import os
import shutil
import signal
import sqlite3
import subprocess
import sys
import time
from collections import Counter
from contextlib import closing
from pathlib import Path
from statistics import median

import psutil

from .final_verify import read_csv, require, sha


VOLUMES = (40, 80, 160, 320)
INTERVAL = 0.01
KEY_FIELDS = ("site_id", "split", "url", "section_name", "row_order", "service_name")


def command(root, source, a_snapshot, workers, pages, state_dir):
    args = [
        sys.executable, "-m", "parsers.parser_b.batch", "--canonical", str(source),
        "--archive-root", str(root), "--split", "all", "--limit", str(pages),
        "--state", str(state_dir / "state.sqlite3"),
        "--output", str(state_dir / "predictions.csv"), "--workers", str(workers),
    ]
    if a_snapshot is not None:
        args.extend(("--a-snapshot", str(a_snapshot)))
    return args


def trace_rows(log):
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]


def sample_run(args, directory, label, interrupt=False):
    stdout = directory / f"{label}.stdout"
    stderr = directory / f"{label}.jsonl"
    peak_rss = peak_processes = 0
    start = time.perf_counter()
    with stdout.open("wb") as out, stderr.open("wb") as trace:
        pid_file = directory / f'{label}.pids.json'
        environment = dict(os.environ, PRICEPARCEL_PID_FILE=str(pid_file.resolve()))
        with subprocess.Popen(args, stdout=out, stderr=trace, start_new_session=True, env=environment) as process:
            tree = psutil.Process(process.pid)
            while process.poll() is None:
                if interrupt and b'"event": "saved"' in stderr.read_bytes():
                    os.killpg(process.pid, signal.SIGKILL)
                    break
                pids = {process.pid}
                if pid_file.exists():
                    pids.update(json.loads(pid_file.read_text())['pids'])
                children = []
                for pid in pids:
                    try:
                        children.append(psutil.Process(pid))
                    except psutil.NoSuchProcess:
                        pass
                rss = []
                for item in children:
                    try:
                        rss.append(item.memory_info().rss)
                    except psutil.NoSuchProcess:
                        pass
                peak_rss = max(peak_rss, sum(rss))
                peak_processes = max(peak_processes, len(rss))
                time.sleep(INTERVAL)
            status = process.wait()
    seconds = time.perf_counter() - start
    events = trace_rows(stderr)
    if interrupt:
        require(status == -signal.SIGKILL, f"{stderr}: не удалось остановить работающий процесс")
        return {"exit_code": status}
    require(status in (0, 2) and events and events[-1]["event"] == "finished",
            f"Запуск не завершился, см. {stderr}")
    result = events[-1]
    return {
        "exit_code": status, "seconds": seconds, "peak_rss_bytes": peak_rss,
        "peak_processes": peak_processes, "rows": result["rows"], "empty_pages": result["empty"],
        "errors": result["errors"], "saved": result["saved"], "processed": result["processed"],
        "error_positions": sorted(event["position"] for event in events if event["event"] == "page_error"),
    }


def output_summary(path):
    rows = read_csv(path)
    keys = [tuple(row[k] for k in KEY_FIELDS) for row in rows]
    priced_pages = {(row["site_id"], row["url"], row["section_name"]) for row in rows
                    if row["price_type"] != "missing" and row["amount"] != ""}
    return {"rows": len(rows), "duplicate_keys": len(keys) - len(set(keys)),
            "pages_with_prices": len(priced_pages), "sha256": sha(path)}


def compare(base, candidate):
    first = base.read_bytes()
    second = candidate.read_bytes()
    reference = Counter(tuple(row.items()) for row in read_csv(base))
    actual = Counter(tuple(row.items()) for row in read_csv(candidate))
    return {
        "byte_identical_in_order": first == second, "missing_rows": sum((reference - actual).values()),
        "extra_rows": sum((actual - reference).values()), **output_summary(candidate),
    }


def checkpoint(directory):
    with closing(sqlite3.connect(directory / "state.sqlite3")) as state:
        saved = state.execute("SELECT position, payload FROM pages ORDER BY position").fetchall()
    return {"saved": len(saved), "positions": [number for number, _ in saved],
            "rows": sum(len(json.loads(value)) for _, value in saved)}


def recovery(root, source, a_snapshot, out, baseline, baseline_run, pages):
    interrupted = out / "interrupted"
    interrupted.mkdir()
    args = command(root, source, a_snapshot, 2, pages, interrupted)
    killed = sample_run(args, interrupted, "killed", interrupt=True)
    before = checkpoint(interrupted)
    require(0 < before["saved"] < baseline_run["saved"], "SIGKILL не оставил частичную контрольную точку")
    continued = sample_run(args, interrupted, "resumed")
    result = compare(baseline, interrupted / "predictions.csv")
    require(result["byte_identical_in_order"] and continued["error_positions"] ==
            baseline_run["error_positions"], "Возобновление после SIGKILL расходится с непрерывным запуском")

    fault = out / "page_error"
    shadow = fault / "input"
    shadow.mkdir(parents=True)
    manifest_rows = read_csv(source)[:pages]
    counts = Counter(row["archive_path"] for row in manifest_rows)
    failure = next(i for i, row in enumerate(manifest_rows)
                   if i not in baseline_run["error_positions"] and counts[row["archive_path"]] == 1)
    for i, row in enumerate(manifest_rows):
        if i != failure:
            destination = shadow / row["archive_path"]
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(root / row["archive_path"], destination)
    args = command(shadow, source, a_snapshot, 2, pages, fault)
    failed = sample_run(args, fault, "missing_file")
    partial = checkpoint(fault)
    require(failed["exit_code"] == 2 and failed["saved"] == baseline_run["saved"] - 1
            and set(failed["error_positions"]) == set(baseline_run["error_positions"]) | {failure},
            "Отсутствие файла не изолировано")
    name = manifest_rows[failure]["archive_path"]
    target = shadow / name
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(root / name, target)
    retried = sample_run(args, fault, "restored_file")
    retry_result = compare(baseline, fault / "predictions.csv")
    require(retry_result["byte_identical_in_order"] and retried["error_positions"] ==
            baseline_run["error_positions"], "Восстановление файла изменило итог")
    return {
        "sigkill": {"exit_code": killed["exit_code"], "before_resume": before,
                    "after_resume": checkpoint(interrupted), "comparison": result},
        "missing_file": {"position_zero_based": failure, "archive_path": name,
                         "exit_code": failed["exit_code"], "partial_checkpoint": partial,
                         "after_retry": checkpoint(fault), "comparison": retry_result},
    }


def run(args):
    root, source, out = args.archive_root.resolve(), args.sources.resolve(), args.out.resolve()
    out.mkdir(parents=True)
    lock = json.loads(args.freeze.read_text(encoding="utf-8"))
    require(sha(source) == lock["input_files"]["data/benchmark_sources.csv"]["actual"],
            "Очередь расходится с зафиксированной")
    base = Path(__file__).resolve().parents[1]
    for path, expected in lock["code_b"].items():
        require(sha(base / path) == expected, f"Код Б изменился после фиксации: {path}")
    for path, expected in lock["code_a"].items():
        require(sha(args.a_snapshot / path) == expected, f"Код A изменился после фиксации: {path}")
    table = []
    summary = {
        "input_freeze_sha256": sha(args.freeze), "rss_sampling_interval_seconds": INTERVAL,
        "memory": "sampled sum of RSS of run parent, registered pool workers, resource tracker and forkserver; known PID registration avoids system enumeration; includes shared memory in each process",
        "cpu": psutil.cpu_count(), "ram_bytes": psutil.virtual_memory().total,
        "repeat_count": args.repeats, "comparisons": {}, "recovery": {},
    }
    for method, snapshot in (("A", args.a_snapshot.resolve()), ("B", None)):
        matches = {}
        for pages in VOLUMES:
            baseline_path = None
            baseline_metrics = None
            matches[pages] = []
            samples_by_mode = {1: [], 2: []}
            for repeat in range(1, args.repeats + 1):
                for workers in (1, 2):
                    directory = out / f"{method}-{pages}-w{workers}-r{repeat}"
                    directory.mkdir()
                    cmd = command(root, source, snapshot, workers, pages, directory)
                    sample = sample_run(cmd, directory, "run")
                    output = directory / "predictions.csv"
                    if baseline_path is None:
                        baseline_path, baseline_metrics = output, sample
                        require(sample["rows"] > 0, f"{method} на {pages}: пустой результат")
                    comparison = compare(baseline_path, output)
                    require(comparison["byte_identical_in_order"] and
                            sample["error_positions"] == baseline_metrics["error_positions"],
                            f"Невоспроизводимый запуск {directory}")
                    matches[pages].append({"workers": workers, "repeat": repeat, **comparison, **sample})
                    samples_by_mode[workers].append(sample)
            for workers, samples in samples_by_mode.items():
                table.append({
                    "method": method, "version": lock["parser_versions"][method],
                    "pages": pages, "dataset": "real_sections", "workers": workers, "repeats": len(samples),
                    "wall_seconds_median": round(median(s["seconds"] for s in samples), 3),
                    "peak_rss_mib_max": round(max(s["peak_rss_bytes"] for s in samples) / 1024**2, 2),
                    "pages_per_second_median": round(median(pages / s["seconds"] for s in samples), 2),
                    "rows": samples[0]["rows"], "pages_with_prices": output_summary(baseline_path)["pages_with_prices"],
                    "empty_pages": samples[0]["empty_pages"],
                    "errors": samples[0]["errors"],
                })
            print(f"{method} {pages}: {baseline_metrics['rows']} rows, "
                  f"{baseline_metrics['errors']} errors", flush=True)
            if pages == VOLUMES[0]:
                recovery_dir = out / f"{method}-recovery"
                recovery_dir.mkdir()
                summary["recovery"][method] = recovery(
                    root, source, snapshot, recovery_dir, baseline_path, baseline_metrics, pages,
                )
        summary["comparisons"][method] = matches
    with (out / "benchmarks.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=table[0].keys())
        writer.writeheader()
        writer.writerows(table)
    (out / "comparisons.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("archive-root", "sources", "a-snapshot", "freeze", "out"):
        parser.add_argument(f"--{flag}", type=Path, required=True)
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats должен быть положительным")
    run(args)


if __name__ == "__main__":
    main()

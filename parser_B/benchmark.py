"""Замер последовательного и многопроцессного парсера на локальном train."""

import argparse
import csv
import hashlib
import json
import os
import platform
import signal
import sqlite3
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

import psutil


def command(source, state, output, workers):
    flag = "--sources" if source.name == "sources.csv" else "--manifest"
    return [
        sys.executable, "-m", "parser_B.batch", flag, str(source), "--state", str(state),
        "--output", str(output), "--workers", str(workers),
    ]


def files(directory, name):
    return [directory / f"{name}.{extension}" for extension in ("sqlite3", "csv", "jsonl")]


def csv_rows(file):
    with file.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def compare(reference, candidate):
    rows = csv_rows(reference)
    extracted = csv_rows(candidate)
    key_fields = ("site_id", "url", "section_name", "row_order", "service_name")
    keys = [tuple(row[field] for field in key_fields) for row in extracted]
    expected = Counter(tuple(row.items()) for row in rows)
    actual = Counter(tuple(row.items()) for row in extracted)
    return {
        "identical": reference.read_bytes() == candidate.read_bytes(),
        "rows": len(extracted),
        "duplicates": len(keys) - len(set(keys)),
        "missing_rows": sum((expected - actual).values()),
        "sha256": hashlib.sha256(candidate.read_bytes()).hexdigest(),
    }


def snapshot(source, target, volume, missing=()):
    with source.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        originals = [row for row in reader if row["split"] == "train"
                     and row["section_status"] == "frozen_v1" and row["status"] == "downloaded"]
        fields = reader.fieldnames
    repository = source.parent.parent
    data = target.parent / "data"
    data.mkdir(parents=True)
    target = data / "sources.csv"
    paths = []
    with target.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for index in range(volume):
            row = originals[index % len(originals)].copy()
            path = repository / row["archive_path"]
            if index in missing:
                staged_path = data / f"recover-{index}.html"
                paths.append((staged_path, path))
                path = staged_path
            if volume > len(originals):
                delimiter = "&" if "?" in row["url"] else "?"
                row["url"] += f"{delimiter}benchmark_copy={index + 1}"
            row["archive_path"] = str(path)
            writer.writerow(row)
    return target, paths


def timed_run(source, directory, name, workers, pages):
    state, output, log = files(directory, name)
    peak = 0
    peak_processes = 0
    with log.open("w", encoding="utf-8") as trace:
        start = time.perf_counter()
        proc = subprocess.Popen(command(source, state, output, workers), stderr=trace)
        tree = psutil.Process(proc.pid)
        while proc.poll() is None:
            try:
                processes = [tree, *tree.children(recursive=True)]
            except psutil.NoSuchProcess:
                break
            rss = 0
            active = 0
            for child in processes:
                try:
                    rss += child.memory_info().rss
                    active += 1
                except psutil.NoSuchProcess:
                    continue
            peak = max(peak, rss)
            peak_processes = max(peak_processes, active)
            time.sleep(0.01)
        seconds = time.perf_counter() - start
    if proc.wait():
        raise RuntimeError(f"Ошибка запуска, см. {log}")
    return output, {
        "volume_pages": pages, "mode": "sequential" if workers == 1 else "multiprocess",
        "workers": workers, "seconds": round(seconds, 3),
        "peak_ram_mb": round(peak / 1024**2, 2), "pages_per_sec": round(pages / seconds, 2),
        "peak_processes": peak_processes,
    }


def recovery_checks(source, directory, reference, pages, workers):
    state, output, interrupted = files(directory, "interrupted")
    # SIGKILL всей группы после подтверждённой транзакции.
    with interrupted.open("w", encoding="utf-8") as log:
        proc = subprocess.Popen(
            command(source, state, output, workers), stderr=subprocess.PIPE,
            text=True, start_new_session=True,
        )
        with proc.stderr as trace:
            for line in trace:
                log.write(line)
                if json.loads(line)["event"] == "saved":
                    os.killpg(proc.pid, signal.SIGKILL)
                    break
            log.writelines(trace)
    if proc.wait() != -signal.SIGKILL:
        raise RuntimeError("Процесс не был остановлен SIGKILL")
    with sqlite3.connect(state) as connection:
        saved = connection.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
    assert 0 < saved < pages
    with (directory / "resumed.jsonl").open("w", encoding="utf-8") as trace:
        subprocess.run(command(source, state, output, workers), stderr=trace, check=True)
    resumed = compare(reference, output)
    assert resumed["identical"]

    failed_source, missing = snapshot(source, directory / "error_input" / "sources.csv", pages, missing=(1,))
    state, output, error_log = files(directory, "page_error")
    with error_log.open("w", encoding="utf-8") as trace:
        failed = subprocess.run(command(failed_source, state, output, workers), stderr=trace)
    events = [json.loads(line) for line in error_log.read_text(encoding="utf-8").splitlines()]
    saved_after_error = sum(event["event"] == "saved" for event in events)
    assert failed.returncode == 2 and saved_after_error == pages - 1
    assert any(event["event"] == "page_error" and event["position"] == 1 for event in events)
    for target, original in missing:
        target.write_bytes(original.read_bytes())
    with (directory / "page_retry.jsonl").open("w", encoding="utf-8") as trace:
        subprocess.run(command(failed_source, state, output, workers), stderr=trace, check=True)
    retried = compare(reference, output)
    assert retried["identical"]
    return {
        "signal": "SIGKILL", "saved_before_restart": saved, "stop_and_resume": resumed,
        "page_error_exit_code": failed.returncode, "saved_with_page_error": saved_after_error,
        "page_error_and_retry": retried,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True, help="Новая папка для замеров")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--volumes", type=int, nargs="+", default=[50, 150, 300])
    args = parser.parse_args()
    if args.workers < 2 or any(volume < 1 for volume in args.volumes):
        parser.error("Нужны минимум два рабочих процесса и положительные объёмы")
    args.out.mkdir(parents=True)
    source = args.sources.resolve()
    actual_pages = sum(row["split"] == "train" and row["section_status"] == "frozen_v1"
                       and row["status"] == "downloaded" for row in csv_rows(source))
    measurements = []
    comparisons = {}
    for pages in dict.fromkeys([actual_pages, *args.volumes]):
        current = source if pages == actual_pages else snapshot(
            source, args.out / f"input-{pages}" / "sources.csv", pages,
        )[0]
        sequential, measurement = timed_run(current, args.out, f"sequential-{pages}", 1, pages)
        measurement["dataset"] = "real_train" if pages == actual_pages else "synthetic_repeats"
        measurements.append(measurement)
        parallel, measurement = timed_run(current, args.out, f"parallel-{pages}", args.workers, pages)
        measurement["dataset"] = "real_train" if pages == actual_pages else "synthetic_repeats"
        measurements.append(measurement)
        same = compare(sequential, parallel)
        assert same["identical"] and same["duplicates"] == 0
        comparisons[pages] = same
        if pages == actual_pages:
            checks = recovery_checks(current, args.out, sequential, actual_pages, args.workers)
    with (args.out / "benchmarks.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=measurements[0].keys())
        writer.writeheader()
        writer.writerows(measurements)
    summary = {
        "environment": {
            "platform": platform.platform(), "python": platform.python_version(),
            "logical_cpu": psutil.cpu_count(), "physical_cpu": psutil.cpu_count(logical=False),
            "ram_bytes": psutil.virtual_memory().total,
            "memory_method": "peak sampled sum of RSS of parent and descendants, 10 ms interval",
        },
        "sources_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "actual_train_pages": actual_pages,
        "synthetic_volumes": args.volumes,
        "sequential_vs_parallel": comparisons,
        "restart_checks": checks,
    }
    (args.out / "comparisons.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

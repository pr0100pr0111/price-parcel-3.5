import argparse
import csv
import hashlib
import json
import platform
import subprocess
import sys
import time
from pathlib import Path

from .run_train import collect_sections
from .parcel import VERSION


def measure(sources, output_dir, dataset):
    # psutil нужен только для измерения памяти, не для обычного парсинга.
    import psutil

    sources = sources.resolve()
    sections = collect_sections(sources, None)
    pages = {(s["site_id"], s["url"]) for s in sections}
    if dataset == "real_train" and any("benchmark_copy=" in s["url"] for s in sections):
        raise ValueError("Искусственные копии нужно обозначить synthetic_repeats")

    output_dir = output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=False)
    output = output_dir / "predictions_a.csv"
    command = [
        sys.executable, "-m", "Parcel_A.run_train",
        "--sources", str(sources), "--output", str(output),
    ]

    peak_rss = 0
    peak_processes = 0
    with (output_dir / "run.log").open("w", encoding="utf-8") as log:
        started = time.perf_counter()
        process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT)
        try:
            while process.poll() is None:
                try:
                    root = psutil.Process(process.pid)
                    processes = [root] + root.children(recursive=True)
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
                peak_rss = max(peak_rss, rss)
                peak_processes = max(peak_processes, active)
                time.sleep(0.01)
        except BaseException:
            if process.poll() is None:
                process.kill()
            process.wait()
            raise
        exit_code = process.wait()
        seconds = time.perf_counter() - started

    if exit_code != 0:
        raise RuntimeError("Замер завершился ошибкой; см. run.log")
    if peak_processes == 0:
        raise RuntimeError("Не удалось измерить память процесса")

    measurement = {
        "volume_pages": len(pages),
        "mode": "sequential",
        "workers": 1,
        "seconds": round(seconds, 3),
        "peak_ram_mb": round(peak_rss / 1024**2, 2),
        "pages_per_sec": round(len(pages) / seconds, 2),
        "peak_processes": peak_processes,
        "dataset": dataset,
    }
    with (output_dir / "benchmarks.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(measurement))
        writer.writeheader()
        writer.writerow(measurement)

    result = json.loads((output_dir / "predictions_a_run.json").read_text(encoding="utf-8"))
    summary = {
        "method": "A",
        "parser_version": VERSION,
        "sources_sha256": hashlib.sha256(sources.read_bytes()).hexdigest(),
        "csv_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
        "sections": len(sections),
        "offers": result["offers"],
        "environment": {
            "platform": platform.platform(),
            "python": platform.python_version(),
            "psutil": psutil.__version__,
            "logical_cpu": psutil.cpu_count(),
            "physical_cpu": psutil.cpu_count(logical=False),
            "ram_bytes": psutil.virtual_memory().total,
            "memory_method": "sampled sum of parent and descendant RSS, interval 10 ms",
        },
        "measurement": measurement,
    }
    (output_dir / "measurement.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--dataset", required=True, choices=("real_train", "synthetic_repeats"))
    args = parser.parse_args()
    try:
        measure(args.sources, args.out, args.dataset)
    except ImportError:
        parser.exit(1, "Для замеров установите psutil: python -m pip install psutil==7.2.2\n")
    except (RuntimeError, OSError, ValueError) as error:
        parser.exit(1, f"Ошибка: {error}\n")


if __name__ == "__main__":
    main()

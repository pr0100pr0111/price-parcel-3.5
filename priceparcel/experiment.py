"""Run fresh and interrupted processes in disposable folders, compare every CSV row."""

import subprocess
import sys
import time
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import psutil
from .archive import pages, read, digest, write_csv, PRED


def invoke(folder, workers, n, crash=0):
    command = [
        sys.executable,
        "-m",
        "priceparcel.batch",
        "--out",
        str(folder),
        "--workers",
        str(workers),
        "--limit",
        str(n),
    ]
    if crash:
        command += ["--simulate-crash", str(crash)]
    start = time.perf_counter()
    task = psutil.Popen(command, stdout=subprocess.PIPE, text=True)
    peak = 0
    while task.poll() is None:
        try:
            peak = max(
                peak, sum(p.memory_info().rss for p in [task] + task.children(recursive=True))
            )
        except psutil.NoSuchProcess:
            pass
        time.sleep(0.025)
    out = task.communicate(timeout=10)[0].strip()
    if task.returncode != (79 if crash else 0):
        raise RuntimeError(f"{command}: {task.returncode}")
    return dict(
        volume_pages=n,
        mode=f"{workers} proc",
        seconds=round(time.perf_counter() - start, 4),
        peak_ram_mb=round(peak / 2**20, 2),
    ), out


def results(path, m):
    file = path / f"predictions_{m}.csv"
    return digest(file.read_bytes()), Counter(tuple(x[c] for c in PRED) for x in read(file, PRED))


def experiment(dest):
    total = len(pages())
    speed = []
    checks = []
    with TemporaryDirectory() as d:
        for n in (5, 12, total):
            base = Path(d) / str(n)
            for w in (1, 2):
                out = base / str(w)
                b, _ = invoke(out, w, n)
                b["pages_per_sec"] = round(n / b["seconds"], 3)
                for m in "ab":
                    if results(base / "1", m) != results(out, m):
                        raise RuntimeError("Расхождение процессов")
                speed.append(b)
        for w in (1, 2):
            for point in (8, 16):
                tmp = Path(d) / f"interrupted-{w}-{point}"
                invoke(tmp, w, total, point + 1)
                _, log = invoke(tmp, w, total)
                if f", {point} restored." not in log:
                    raise RuntimeError(log)
                for m in "ab":
                    h, orig = results(base / "1", m)
                    h2, actual = results(tmp, m)
                    checks.append(
                        dict(
                            mode=f"{w} proc",
                            volume_pages=total,
                            stopped_at_share=round(point / total, 4),
                            completed=point,
                            method=m.upper(),
                            duplicates=sum((actual - orig).values()),
                            losses=sum((orig - actual).values()),
                            rows=sum(actual.values()),
                            identical=h == h2,
                            continuous_sha256=h,
                            resumed_sha256=h2,
                        )
                    )
                    if h != h2 or orig != actual:
                        raise RuntimeError("Расхождение после перезапуска")
        for m in "ab":
            (dest / f"predictions_{m}.csv").write_bytes(
                (base / "1" / f"predictions_{m}.csv").read_bytes()
            )
    for name, rows in [("benchmarks", speed), ("restart_checks", checks)]:
        write_csv(dest / (name + ".csv"), rows, list(rows[0]))
    print("Restart checks:", len(checks))


if __name__ == "__main__":
    experiment(Path("data"))

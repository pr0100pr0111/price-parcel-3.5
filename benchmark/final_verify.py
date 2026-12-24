"""Проверяет FINAL-INPUTS-1 и фиксирует входы и исполняемый код до holdout."""

import argparse
import csv
import hashlib
import json
import platform
from collections import Counter
from importlib.metadata import version
from pathlib import Path

from parsers.parser_b import canonical, parse_tables


DELIVERY_HASHES = {
    "evaluation_sources.csv": "46c90681aca29bbbc17c8a14630532f24ce571bc308994039dc8d1d3a8c733f6",
    "benchmark_sources.csv": "977652076541f0f0d196f626319c5344d5c8e76e6a1eca30fd3457c0b5daf6ae",
    "benchmark_queue.csv": "ea38a130a804ee6a264f4246bf07235c9422ddd4fc4bb6b12a1dc68db5cb101e",
}
LOCK_HASH = "be35289e8831be5b58bb4175b31e4e1718ccddb2687f92e5562fc403fcc0fb0e"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify(root, lock, queue, snapshot):
    require(sha(lock) == LOCK_HASH, "Неверный координаторский inputs.json")
    inputs = json.loads(lock.read_text(encoding="utf-8"))
    require(sha(queue) == inputs["files"]["data/benchmark_queue.csv"], "Неверная эталонная очередь")
    hashes = {}
    for filename, canonical_hash in inputs["files"].items():
        path = root / filename
        digest = sha(path)
        require(digest in {canonical_hash, DELIVERY_HASHES.get(path.name)}, f"Неверный хэш {filename}")
        hashes[filename] = {"expected": canonical_hash, "actual": digest}

    reference = read_csv(queue)
    adapter = read_csv(root / "data/benchmark_queue.csv")
    benchmark = read_csv(root / "data/benchmark_sources.csv")
    fields = ("page_id", "site_id", "split", "url", "section_name", "rows", "text_sha256")
    for position, (expected, ordered, source) in enumerate(zip(reference, adapter, benchmark, strict=True), 1):
        require(int(expected["rank"]) == position, f"Неверный rank {position}")
        require(int(ordered.get("position", ordered.get("rank"))) == position, f"Неверный position {position}")
        require(all(expected[k] == ordered[k] == source[k] for k in fields),
                f"Расхождение очереди в позиции {position}")
    require(len(benchmark) == 320 and Counter(row["split"] for row in benchmark) ==
            {"train": 182, "holdout": 138}, "Неверный размер или split очереди")
    require(len({row["url"] for row in benchmark}) == 320, "URL повторяются в очереди")

    evaluation = read_csv(root / "data/evaluation_sources.csv")
    sections = read_csv(root / "data/sections.csv")
    key = lambda row: (row["site_id"], row["split"], row["url"], row["section_name"],
                       row["sha256"], json.loads(row["section_locator"]))
    require(len(evaluation) == len(sections) == 28 and len({row["url"] for row in evaluation}) == 21,
            "Неверный размер набора качества")
    require(all(key(a) == key(b) for a, b in zip(evaluation, sections, strict=True)),
            "Адаптер качества не совпадает с исходными объявленными разделами")
    checked = {}
    for name in ("evaluation_sources", "benchmark_sources"):
        pages = canonical.load_pages(root / f"data/{name}.csv", root, "all")
        for path, *_, expected in pages:
            if path not in checked:
                checked[path] = sha(path)
            require(checked[path] == expected, f"{path}: неверный SHA-256 HTML")

    base = Path(__file__).resolve().parents[1]
    parser_a = canonical.snapshot_dir(snapshot)
    require(all((parser_a / name).is_file()
                for name in ("parcel.py", "normalization.py", "html_reader.py")), "Неполный снимок A")
    code = [*sorted((base / "parsers/parser_b").glob("*.py")),
            *sorted((base / "benchmark").glob("*.py"))]
    external = sorted(parser_a.glob("*.py")) + [parser_a / "patterns.json"]
    return {
        "input_lock_sha256": sha(lock), "reference_queue_sha256": sha(queue),
        "snapshot_commits": inputs["branches"], "input_files": hashes,
        "html_hashes_verified": len(checked),
        "evaluation": {"sections": 28, "urls": 21, "splits": dict(Counter(r["split"] for r in evaluation))},
        "benchmark": {"sections": 320, "splits": dict(Counter(r["split"] for r in benchmark))},
        "parser_versions": {"A": canonical.external_a(snapshot).VERSION, "B": parse_tables.PARSER_VERSION},
        "code_b": {str(path.relative_to(base)): sha(path) for path in code},
        "code_a": {str(path.relative_to(snapshot)): sha(path) for path in external},
        "environment": {
            "platform": platform.platform(), "python": platform.python_version(),
            "packages": {name: version(name) for name in ("beautifulsoup4", "soupsieve", "psutil")},
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("archive-root", "inputs-lock", "reference-queue", "a-snapshot", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    result = verify(args.archive_root.resolve(), args.inputs_lock, args.reference_queue,
                    args.a_snapshot.resolve())
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    main()

import argparse
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from .run_train import (VERSION, atomic_json, atomic_csv, source_sections,
                        checked_html, code_hashes, sha256_file, run)


def make_freeze(sources, root):
    sections = source_sections(sources, "all", root)
    counts = Counter(section["split"] for section in sections)
    urls = len({section["url"] for section in sections})
    if counts != {"train": 22, "holdout": 6} or urls != 21:
        raise ValueError(f"Не тот набор FINAL-INPUTS-1: {dict(counts)}, {urls} URL")
    inputs = []
    for section in sections:
        checked_html(section)  # Проверка, не разбор HTML.
        inputs.append({key: section[key] for key in
                       ("site_id", "split", "url", "section_name", "sha256", "locator")})
    code = code_hashes()
    code["run_final.py"] = sha256_file(Path(__file__))
    return {"parser_version": VERSION, "code_sha256": code,
            "code_bundle_sha256": hashlib.sha256(json.dumps(code, sort_keys=True).encode()).hexdigest(),
            "sources_sha256": sha256_file(sources),
            "sections": inputs, "counts": dict(counts), "urls": urls}


def final_run(sources, root, output_dir, expected_sha256, resume=False):
    if sha256_file(sources) != expected_sha256:
        raise ValueError("SHA-256 манифеста не совпадает с указанным")
    frozen = make_freeze(sources, root)
    output_dir.mkdir(parents=True, exist_ok=resume)
    freeze_file = output_dir / "freeze.json"
    if resume:
        old = json.loads(freeze_file.read_text(encoding="utf-8"))
        if old["inputs"] != frozen:
            raise ValueError("Заморозка изменилась; нужен новый каталог и решение координатора")
    else:
        atomic_json(freeze_file, {"frozen_at_utc": datetime.now(timezone.utc).isoformat(), "inputs": frozen})
    print("Заморозка записана и проверена:", frozen["code_bundle_sha256"], flush=True)

    rows, log = run(sources, output=output_dir / "predictions_a.csv",
                    resume=resume, split="all", root=root)
    for split in ("train", "holdout"):
        selected = [row for row in rows if row["split"] == split]
        atomic_csv(output_dir / f"predictions_a_{split}.csv", selected)
        atomic_csv(output_dir / f"audit_{split}.csv", selected, audit=True)
    if make_freeze(sources, root) != frozen:
        raise ValueError("Код или входы изменились в ходе запуска")
    summary = {"freeze_sha256": sha256_file(freeze_file), **frozen,
               "offers": dict(Counter(row["split"] for row in rows)),
               "section_status": dict(Counter(entry["status"] for entry in log)),
               "errors": [entry for entry in log if entry["status"] != "ok"],
               "files": {p.name: sha256_file(p) for p in sorted(output_dir.iterdir()) if p.is_file()
                         and p.name != "run_manifest.json"}}
    atomic_json(output_dir / "run_manifest.json", summary)
    return 1 if summary["errors"] else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", type=Path, required=True)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--sources-sha256", required=True)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    raise SystemExit(final_run(args.sources, args.root, args.output_dir, args.sources_sha256, args.resume))

import argparse
import csv
from collections import Counter
import hashlib
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

from .run_train import source_sections


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def execute(command, log_path, cwd=None):
    with log_path.open("w", encoding="utf-8") as log:
        result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, cwd=cwd)
    return result.returncode


def stop_process(command, output_dir):
    """Запускаем настоящий CLI и убиваем процесс после нескольких сохранений."""
    checkpoint = output_dir / "stopped_checkpoint.json"
    with (output_dir / "stopped.log").open("w", encoding="utf-8") as log:
        process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + 60
            while process.poll() is None:
                if checkpoint.exists():
                    state = read_json(checkpoint)
                    if len(state["results"]) >= 3:
                        process.kill()
                        break
                if time.monotonic() > deadline:
                    raise RuntimeError("Не удалось поймать промежуточное сохранение")
                time.sleep(0.002)
        finally:
            if process.poll() is None:
                process.kill()
            code = process.wait()

    state = read_json(checkpoint)
    count = len(state["results"])
    if code != -9 or not 0 < count < state["total_sections"]:
        raise RuntimeError("Процесс не был остановлен посреди обработки")
    shutil.copyfile(checkpoint, output_dir / "stopped_before_resume.json")
    shutil.copyfile(output_dir / "stopped.csv", output_dir / "stopped_partial.csv")
    return {
        "exit_code": code,
        "saved_sections": count,
        "saved_offers": sum(len(entry["rows"]) for entry in state["results"].values()),
    }


def copy_train(sources, destination, root):
    """Копируем только train HTML; манифест остаётся тем же."""
    root = root.resolve()
    sections = source_sections(sources, root=root)
    frequencies = Counter(section["path"] for section in sections)
    for section in sections:
        path = section["path"]
        target = destination / path.relative_to(root)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
    manifest = destination / "data" / "sources.csv"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(sources, manifest)
    damaged = next(section["path"] for section in sections[1:]
                   if frequencies[section["path"]] == 1)
    return manifest, destination / damaged.relative_to(root)


def compare(baseline, candidate):
    with candidate.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    keys = set()
    for row in rows:
        keys.add(tuple(row[k] for k in ("site_id", "split", "url", "section_name", "row_order", "service_name")))
    identical = baseline.read_bytes() == candidate.read_bytes()
    duplicate_count = len(rows) - len(keys)
    if not identical or duplicate_count:
        raise RuntimeError(f"Результаты не совпали: {candidate}")
    return {"rows": len(rows), "duplicates": duplicate_count, "byte_identical": identical}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", type=Path, required=True)
    parser.add_argument("--pilot", type=Path)
    parser.add_argument("--root", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()

    out = args.output_dir.resolve()
    out.mkdir(parents=True, exist_ok=False)
    root = args.root or args.sources.resolve().parent.parent
    copied_sources, damaged = copy_train(args.sources, out / "train_copy", root)
    prefix = [sys.executable, "-m", "Parcel_A.run_train", "--sources", str(copied_sources),
              "--root", str(out / "train_copy"), "--split", "train"]
    if args.pilot:
        prefix += ["--pilot", str(args.pilot.resolve())]

    baseline = out / "baseline.csv"
    stopped = out / "stopped.csv"
    failed = out / "page_error.csv"
    if execute(prefix + ["--output", str(baseline)], out / "baseline.log") != 0:
        raise RuntimeError("Обычный проход завершился ошибкой")

    stop = stop_process(prefix + ["--output", str(stopped)], out)
    if execute(prefix + ["--output", str(stopped), "--resume"], out / "stopped_resume.log") != 0:
        raise RuntimeError("Не удалось продолжить остановленный проход")

    # Удаляем временно один HTML из копии архива, после ошибки возвращаем его.
    original = damaged.read_bytes()
    damaged.unlink()
    try:
        code = execute(prefix + ["--output", str(failed)], out / "page_error.log")
    finally:
        damaged.write_bytes(original)
    report = read_json(out / "page_error_run.json")
    if code != 1 or report["failed_sections"] != 1 or report["pending_sections"] != 0:
        raise RuntimeError("Ожидалась одна ошибка и обработка всех остальных секций")
    shutil.copyfile(failed, out / "page_error_partial.csv")
    shutil.copyfile(out / "page_error_run.json", out / "page_error_before_resume.json")

    if execute(prefix + ["--output", str(failed), "--resume"], out / "page_error_resume.log") != 0:
        raise RuntimeError("Не удалось повторно обработать исправленный HTML")
    stop.update(compare(baseline, stopped))
    error = compare(baseline, failed)
    error.update({
        "exit_code_before_resume": code,
        "completed_before_resume": report["completed_sections"],
        "failed_before_resume": report["failed_sections"],
        "offers_before_resume": report["offers"],
    })
    for candidate in ("stopped_audit.csv", "page_error_audit.csv"):
        if (out / "baseline_audit.csv").read_bytes() != (out / candidate).read_bytes():
            raise RuntimeError("Аудит после перезапуска отличается")
    # Полный успешный checkpoint должен отвергать новый код, HTML и локатор.
    before = baseline.read_bytes()
    checkpoint = (out / "baseline_checkpoint.json").read_bytes()
    resume_command = prefix + ["--output", str(baseline), "--resume"]
    if execute(resume_command, out / "repeat.log") != 0:
        raise RuntimeError("Повтор без изменений завершился ошибкой")
    repeated = compare(stopped, baseline)
    if (out / "baseline_checkpoint.json").read_bytes() != checkpoint:
        raise RuntimeError("Повтор без изменений изменил checkpoint")

    def reject(name, cwd=None):
        log_path = out / (name + ".log")
        code = execute(resume_command, log_path, cwd)
        if code != 1 or "--restart" not in log_path.read_text(encoding="utf-8"):
            raise RuntimeError(f"Устаревший checkpoint не отклонён: {name}")
        if baseline.read_bytes() != before or (out / "baseline_checkpoint.json").read_bytes() != checkpoint:
            raise RuntimeError(f"Изменён успешный результат: {name}")
        return {"exit_code": code, "rejected": True, "unchanged": True}

    original = damaged.read_bytes()
    try:
        damaged.write_bytes(original + b" ")
        stale_html = reject("stale_html")
    finally:
        damaged.write_bytes(original)

    original = copied_sources.read_bytes()
    try:
        with copied_sources.open(encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file)
            columns = reader.fieldnames
            rows = list(reader)
        first = next(row for row in rows if row["split"] == "train")
        first["section_locator"] = '{"root":"div","index":999}'
        with copied_sources.open("w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)
        stale_locator = reject("stale_locator")
    finally:
        copied_sources.write_bytes(original)

    code_copy = out / "code_copy"
    shutil.copytree(Path(__file__).resolve().parent, code_copy / "Parcel_A",
                    ignore=shutil.ignore_patterns("__pycache__", "reports", "*.csv"))
    adapter = code_copy / "Parcel_A" / "adapter.py"
    with adapter.open("a", encoding="utf-8") as file:
        file.write("\n# changed code for checkpoint test\n")
    stale_code = reject("stale_code", code_copy)

    summary = {"real_stop": stop, "page_error": error, "repeat": repeated,
               "stale_html": stale_html, "stale_locator": stale_locator,
               "stale_code": stale_code, "audit_byte_identical": True,
               "csv_sha256": hashlib.sha256(before).hexdigest()}
    (out / "verification.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

"""Use the team's evaluator with strict v1.0 CSV inputs. Keep draft outputs isolated."""

from pathlib import Path
from datetime import datetime, timezone
import tempfile, subprocess, sys, json, shutil
from .archive import PRED, GOLD, pages, read, write_csv
from .evaluation import FIELDS, validate


def compare(goldfile, folder, confirmed=False):
    gold = read(goldfile, GOLD)
    if confirmed and any(
        not r["labeled_by"].strip() or "draft" in r["labeled_by"].lower() for r in gold
    ):
        raise ValueError("Нужны подтверждения людей")
    with tempfile.TemporaryDirectory() as d:
        target = Path(d) / "scores"
        cmd = [
            sys.executable,
            "-m",
            "priceparcel",
            "evaluate",
            "--gold",
            str(goldfile),
            "--out",
            str(target),
        ]
        quality = []
        for m in "AB":
            path = Path(f"data/predictions_{m.lower()}.csv")
            rows = read(path, PRED)
            for x in rows:
                if x["parser_version"] != m + "-2.0.0":
                    raise ValueError("Неожиданная версия")
                for issue in validate(x):
                    quality.append(dict(method=m, issue=issue, **x))
            cmd += ["--prediction", f"{m}={path}", "--version", f"{m}={m}-2.0.0"]
        subprocess.run(cmd, check=True)
        manifest = json.loads((target / "evaluation_manifest.json").read_text())
        manifest.update(
            status="human_reviewed" if confirmed else "AI_DRAFT_ONLY",
            pages=len({r["url"] for r in gold}),
            sites=len({r["site_id"] for r in gold}),
            fields="All matched equal values (including equal empty fields) / total predictions or reference rows.",
            warning="Не использовать как подтверждённый результат"
            if not confirmed
            else "Проверено по формам команды. См. ограничения разделения сайтов.",
        )
        (target / "evaluation_manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        write_csv(target / "warnings.csv", quality, ["method", "issue", *PRED])
        detail = []
        for r in read(target / "metrics_summary.csv"):
            for f in ["offer", *FIELDS, "exact_row"]:
                prefix = f + "_" if f != "offer" else ""
                count = (
                    "tp"
                    if f == "offer"
                    else ("exact_count" if f == "exact_row" else f + "_correct")
                )
                detail.append(
                    dict(
                        method=r["method"],
                        split=r["split"],
                        field=f,
                        correct=r[count],
                        pred_count=r["pred_count"],
                        gold_count=r["gold_count"],
                        **{k: r[prefix + k] for k in ["precision", "recall"]},
                        **{"macro_" + k: r["macro_" + prefix + k] for k in ["precision", "recall"]},
                    )
                )
        write_csv(target / "metrics_fields.csv", detail, list(detail[0]))
        folder = Path(folder)
        folder.mkdir(exist_ok=True, parents=True)
        for file in target.iterdir():
            shutil.copyfile(file, folder / file.name)


def archive_stats():
    rows = []
    sites = json.loads(Path("config/dataset.json").read_text(encoding="utf-8"))["sites"]
    sources = read("data/sources.csv")
    archived = {p["url"] for p in pages()}
    parsed = set.intersection(*[
        {x["url"] for x in read(f"data/predictions_{m}.csv", PRED)} for m in "ab"
    ])
    today = datetime.now(timezone.utc).date().isoformat()
    for site in sites:
        urls = {r["url"] for r in sources if r["site_id"] == site["site_id"]}
        done = len(urls & archived & parsed)
        rows.append(
            dict(
                site_id=site["site_id"],
                split=site["split"],
                found_urls=len(urls),
                downloaded=len(urls & archived),
                parsed=done,
                rejected=len(urls) - done,
                run_date=today,
            )
        )
    write_csv("data/archive_stats.csv", rows, list(rows[0]))


if __name__ == "__main__":
    archive_stats()
    compare("review/draft.csv", "data/preview")

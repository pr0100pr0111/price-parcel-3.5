"""Compare two independently completed forms; never invent resolutions."""

import csv
import json
from pathlib import Path
from .evaluation import FIELDS, text, number, write_csv


def compare_reviews(folder):
    folder = Path(folder)
    manifest = json.loads((folder / "sample_manifest.json").read_text())
    forms = []
    reviewers = []
    expected = set(manifest["row_keys"])
    for name in ["review_coord.csv", "review_u05.csv"]:
        with (folder / name).open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        if len(rows) != len(expected) or {r["row_key"] for r in rows} != expected:
            raise ValueError(f"{name}: состав выборки изменён или есть дубли")
        identities = {r["reviewer"].strip() for r in rows}
        if (
            len(identities) != 1
            or "" in identities
            or any(text(r["checked"]) not in {"true", "1", "да"} for r in rows)
        ):
            raise ValueError(f"{name}: заполните reviewer и checked=true после реальной проверки")
        reviewers.append(next(iter(identities)))
        forms.append({r["row_key"]: r for r in rows})
    if reviewers[0] == reviewers[1]:
        raise ValueError("Нужны два разных проверяющих")
    diffs = []
    agreements = 0
    for key in manifest["row_keys"]:
        for field in FIELDS:
            left, right = forms[0][key].get(field, ""), forms[1][key].get(field, "")
            equal = (
                number(left) == number(right)
                if field in {"amount", "amount_max"}
                else text(left) == text(right)
            )
            if equal:
                agreements += 1
            else:
                diffs.append(
                    dict(
                        row_key=key,
                        field=field,
                        reviewer1_value=left,
                        reviewer2_value=right,
                        final_value="",
                        resolution_reason="",
                    )
                )
    dest = folder / "reconciliation_pending.csv"
    if dest.exists():
        raise ValueError(
            "Файл расхождений уже существует; сохраните предыдущие решения перед повторным запуском"
        )
    write_csv(
        dest,
        diffs,
        [
            "row_key",
            "field",
            "reviewer1_value",
            "reviewer2_value",
            "final_value",
            "resolution_reason",
        ],
    )
    (folder / "agreement.json").write_text(
        json.dumps(
            dict(
                reviewers=reviewers,
                rows=len(expected),
                field_agreement=agreements / (len(expected) * len(FIELDS)),
                disagreements=len(diffs),
            ),
            ensure_ascii=False,
            indent=2,
        )
    )
    return len(diffs)

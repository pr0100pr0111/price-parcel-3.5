"""Reproduce the two manifests from pinned CSVs without parsing prices."""
import csv
import hashlib
import json
import os
from collections import Counter, defaultdict
from pathlib import Path

from bs4 import BeautifulSoup

ROOT = Path(os.environ.get("HTML_ROOT", "."))
LOCK = json.loads(Path("inputs.lock.json").read_text())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    with open(path, encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def write(path, rows):
    with open(path, "w", encoding="utf-8", newline="") as stream:
        out = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
        out.writeheader()
        out.writerows(rows)


def dump(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def verify():
    for path, digest in LOCK["files"].items():
        if sha(Path(path).read_bytes()) != digest:
            raise ValueError(path)


def inspect(task):
    base, entries = task
    result = []
    path = ROOT / base["archive_path"]
    raw = path.read_bytes() if path.is_file() else b""
    actual = dict(bytes=str(len(raw)), sha256=sha(raw))
    soup = None
    for group, row in entries:
        found = dict(actual)
        errors = {}
        for k in ("site_id", "page_id", "url", "split", "archive_path", "encoding"):
            found[k] = base[k]
        for k, v in found.items():
            if row[k] != v:
                errors[k] = dict(expected=row[k], actual=v)
        if not errors and actual["sha256"] == base["sha256"]:
            try:
                if soup is None:
                    soup = BeautifulSoup(raw.decode(base["encoding"]), "html.parser")
                loc = json.loads(row["section_locator"])
                node = soup.select(loc["root"])[loc["index"]]
                nodes = node.select(loc["rows"])[loc["start"]:loc["end"]]
                texts = [" ".join(x.get_text(" ", strip=True).split()) for x in nodes]
                measured = dict(rows=str(len(texts)), first=texts[0], last=texts[-1],
                                text_sha256=sha("\n".join(texts).encode()))
                # Pilot boundary fields predate whitespace folding in the selected manifest.
                if group == "archive" and row["stage"] == "pilot":
                    measured.update(first=nodes[0].get_text(" ", strip=True),
                                    last=nodes[-1].get_text(" ", strip=True))
                found.update(measured)
                for k, v in measured.items():
                    if group != "quality" and v != row[k]:
                        errors[k] = dict(expected=row[k], actual=v)
            except Exception as exc:
                errors["locator"] = dict(expected=row["section_locator"], actual=str(exc))
        else:
            errors["parse"] = dict(expected=base["sha256"], actual=actual["sha256"])
        result.append(dict(group=group, page_id=row["page_id"], url=row["url"],
                           section_name=row["section_name"], section_locator=row["section_locator"],
                           actual=found, errors=errors))
    return result


def key(r):
    return tuple(r[k] for k in ("site_id", "split", "url", "section_name"))


def summary(rows):
    return dict(sections=len(rows), sites=len({r["site_id"] for r in rows}),
                urls=len({r["url"] for r in rows}), page_ids=len({r["page_id"] for r in rows}),
                splits=Counter(r["split"] for r in rows),
                rows=sum(int(r["rows"] or 0) for r in rows))


def main():
    verify()
    archive, selected, sections, gold = [read("data/"+s+".csv") for s in
                                         ("archive", "selected", "sections", "gold_standard")]
    by_url = {r["url"]: r for r in archive}
    jobs = {u: [( "archive", r)] for u, r in by_url.items()}
    issues, quality = [], []
    for group, rows in (("selected", selected), ("quality", sections)):
        for r in rows:
            base = by_url.get(r["url"])
            if not base:
                issues.append(dict(url=r["url"], page_id=r.get("page_id"), expected=r["sha256"], actual=None))
                continue
            if group == "quality":
                r = base | r | dict(stage="u05", rows="", first="", last="", text_sha256="")
                quality.append(r)
            jobs[r["url"]].append((group, r))
    checks = [c for u, job in jobs.items() for c in inspect((by_url[u], job))]
    issues.extend(c for c in checks if c["errors"])
    for r in quality:
        c = next(c for c in checks if c["group"] == "quality" and
                 c["url"] == r["url"] and c["section_name"] == r["section_name"])
        for k in ("rows", "first", "last", "text_sha256"):
            r[k] = c["actual"].get(k, "")
    benchmark = [r for r in selected if r["split"] in ("train", "holdout")]
    write("data/evaluation_sources.csv", quality)
    write("data/benchmark_sources.csv", benchmark)
    write("data/benchmark_queue.csv", [dict(position=i, **r) for i, r in enumerate(benchmark, 1)])
    groups = dict(archive=archive, selected=selected, benchmark=benchmark, quality=quality)
    sizes = {k: summary(v) for k, v in groups.items()}
    for name, info in sizes.items():
        if name != "quality" and not info["sections"] == info["urls"] == info["page_ids"]:
            issues.append(dict(group=name, error="duplicate URL or page_id"))
    by_site = defaultdict(set)
    for row in archive:
        by_site[row["site_id"]].add(row["split"])
    for site, splits in by_site.items():
        if len(splits) != 1:
            issues.append(dict(site=site, splits=sorted(splits)))
    orders = defaultdict(set)
    for r in gold:
        orders[key(r)].add(int(r["row_order"]))
    if set(orders) != {key(r) for r in quality} or len(orders) != len(quality):
        issues.append(dict(error="gold section keys"))
    for r in quality:
        expected = set(range(1, int(r["rows"] or 0)+1))
        if expected != orders[key(r)]:
            issues.append(dict(page_id=r["page_id"], url=r["url"], section=r["section_name"],
                               expected=sorted(expected), actual=sorted(orders[key(r)])))
    report = dict(version=LOCK["version"], code_sha256=sha(Path(__file__).read_bytes()),
                  inputs=LOCK["files"], summary=sizes, gold_status=Counter(r["annotation_status"] for r in gold),
                  offers=len(gold), excluded=[r["page_id"] for r in archive if r["url"] not in
                                             {p["url"] for p in selected}],
                  unassigned=[r["page_id"] for r in selected if r["split"] == "unassigned"],
                  prefixes={n: summary(benchmark[:n]) for n in (40,80,160,320)},
                  issues=issues, checks=checks)
    dump("audit.json", report)
    print(sizes, len(issues), issues[:1])
    if issues:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

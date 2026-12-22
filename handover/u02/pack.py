"""Pack only referenced pages, evidence, acquisition logs and reproducibility files."""
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from audit import ROOT, read, sha, verify

NAME = "u02_FINAL-INPUTS-1.zip"


def main():
    verify()
    files = {p.as_posix():p for pattern in ("*.py", "*.csv", "*.json", "*.md", "*.txt",
                                           "freeze.sha256", "data/*.csv") for p in Path(".").glob(pattern)}
    for row in read("data/archive.csv") + read("owners.csv"):
        key = "archive_path" if "archive_path" in row else "evidence_path"
        path = row[key]
        if sha((ROOT/path).read_bytes()) != row["sha256"]:
            raise ValueError(path)
        files[path] = ROOT/path
        if key == "evidence_path":
            meta = Path(path).with_suffix(".json")
            files[str(meta)] = ROOT/meta
    for p in (ROOT/"staging/batch").glob("*/requests.jsonl"):
        files[str(p.relative_to(ROOT))] = p
    for row in read("data/archive.csv"):
        if row["archive_path"].endswith("/source.html"):
            meta = Path(row["archive_path"]).with_suffix(".json")
            files[str(meta)] = ROOT/meta
    files["logs/pilot.csv"] = ROOT/("logs/pilot.csv" if (ROOT/"logs/pilot.csv").exists() else "data/sources.csv")
    sums = []
    with ZipFile(NAME, "w") as out:
        for name, path in sorted(files.items()):
            raw = path.read_bytes()
            sums.append(f"{sha(raw)}  {name}\n")
            out.writestr(ZipInfo(name), raw, compress_type=ZIP_DEFLATED)
        Path("SHA256SUMS").write_text("".join(sums))
        out.writestr(ZipInfo("SHA256SUMS"), Path("SHA256SUMS").read_bytes())
    Path("archive.sha256").write_text("".join(f"{sha(Path(p).read_bytes())}  {p}\n"
                                               for p in (NAME, "SHA256SUMS")))
    print(len(files), sha(Path(NAME).read_bytes()))


if __name__ == "__main__":
    main()

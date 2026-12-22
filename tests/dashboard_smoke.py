import csv
from pathlib import Path
from streamlit.testing.v1 import AppTest

root = Path(__file__).resolve().parents[1]
folder = root / "data" / "confirmed"
if not (folder / "evaluation_manifest.json").is_file():
    folder = root / "data" / "preview"
with (folder / "metrics_by_site.csv").open(encoding="utf-8-sig", newline="") as f:
    control_sites = {r["site_id"] for r in csv.DictReader(f) if r["split"] == "holdout"}

app = AppTest.from_file(str(root / "dashboard/app.py"), default_timeout=30).run()
assert not app.exception, app.exception
app.radio[0].set_value("holdout").run()
assert not app.exception, app.exception
assert control_sites and app.metric[0].value == str(len(control_sites))
print("Dashboard OK")

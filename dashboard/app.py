
from pathlib import Path
import json
import os
import sys
import zipfile

import pandas as pd
import streamlit as st

st.set_page_config(page_title="Кейс 05: прайсы", layout="wide")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from priceparcel.store import export, logical
ROOT = export()


def data_dir_from_args():
    args = sys.argv[1:]
    if "--data-dir" in args:
        index = args.index("--data-dir")
        if index + 1 < len(args):
            return Path(args[index + 1])
    env = os.environ.get("PP_DATA_DIR")
    if env:
        return Path(env)
    return None


FOLDER = logical((data_dir_from_args() or (ROOT / "reports" / "final-evaluation-v1")).expanduser(), ROOT)


def load_csv(folder, name):
    path = Path(folder) / name
    if not path.exists():
        return pd.DataFrame()
    try:
        return pd.read_csv(path)
    except Exception as error:
        st.warning(f"{path}: {error}")
        return pd.DataFrame()


def load_archive():
    path = ROOT / "data" / "archive_320.zip"
    if not path.exists():
        return pd.DataFrame()
    with zipfile.ZipFile(path) as bundle:
        pages = pd.read_csv(bundle.open("data/archive.csv"), encoding="utf-8-sig")
        selected = pd.read_csv(bundle.open("data/selected.csv"), encoding="utf-8-sig")
    pages["selected"] = pages["page_id"].isin(selected["page_id"]).astype(int)
    return pages.groupby(["site_id", "split"], as_index=False).agg(
        downloaded=("page_id", "count"), selected=("selected", "sum"))


manifest = {}
manifest_path = FOLDER / "evaluation_manifest.json"
if manifest_path.exists():
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception:
        manifest = {}

gold = load_csv(FOLDER, "gold_standard.csv")
if gold.empty:
    gold = load_csv(ROOT / "data", "gold_standard.csv")
summary = load_csv(FOLDER, "metrics_summary.csv")
by_site = load_csv(FOLDER, "metrics_by_site.csv")
errors = load_csv(FOLDER, "errors_catalog.csv")
benchmarks = load_csv(FOLDER, "benchmarks.csv")
restarts = load_csv(FOLDER, "restart_checks.csv")
archive = load_archive()

if summary.empty and by_site.empty and errors.empty and not manifest:
    state = "empty"
elif "eval-v" in FOLDER.name:
    state = "historical"
elif manifest.get("final_evaluation") is True:
    state = "final"
elif (FOLDER / "PROVISIONAL.txt").exists():
    state = "provisional"
else:
    state = "unverified"

STATE_TEXT = {
    "empty": "данных нет",
    "historical": "HISTORICAL",
    "provisional": "PROVISIONAL",
    "final": "финальный расчёт",
    "unverified": "нет манифеста",
}

st.title("Кейс 05: прайсы из HTML")
try:
    shown = FOLDER.relative_to(ROOT)
except ValueError:
    shown = FOLDER
st.caption(f"Каталог: {shown} | {STATE_TEXT[state]}")

st.subheader("Архив")
if archive.empty:
    st.info("Нет данных по архиву.")
else:
    st.dataframe(archive, width="stretch", hide_index=True)

st.subheader("Качество")
if summary.empty:
    st.info("Нет данных: metrics_summary.csv")
else:
    st.dataframe(summary, width="stretch", hide_index=True)
if by_site.empty:
    st.info("Нет данных: metrics_by_site.csv")
else:
    st.dataframe(by_site, width="stretch", hide_index=True)

st.subheader("Ошибки")
if errors.empty:
    st.info("Нет данных: errors_catalog.csv")
else:
    st.dataframe(errors, width="stretch", hide_index=True)

st.subheader("Производительность")
if benchmarks.empty:
    st.info("Нет данных: benchmarks.csv")
else:
    st.dataframe(benchmarks, width="stretch", hide_index=True)
if restarts.empty:
    st.info("Нет данных: restart_checks.csv")
else:
    st.dataframe(restarts, width="stretch", hide_index=True)

st.subheader("Эталон")
if gold.empty:
    st.info("Нет данных: gold_standard.csv")
else:
    st.write(f"Строк: {len(gold)} | сайтов: {gold['site_id'].nunique()} | страниц: {len(gold[['site_id', 'url']].drop_duplicates())}")
    types = gold["price_type"].value_counts().rename_axis("price_type").reset_index(name="строк")
    st.dataframe(types, width="stretch", hide_index=True)

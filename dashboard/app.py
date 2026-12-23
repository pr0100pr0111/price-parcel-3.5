
from pathlib import Path
import json
import os
import sys
import zipfile

import pandas as pd
import streamlit as st

st.set_page_config(page_title="Кейс 05: прайсы", layout="wide")

ROOT = Path(__file__).resolve().parents[1]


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


FOLDER = (data_dir_from_args() or (ROOT / "reports" / "final-evaluation-v1")).expanduser().resolve()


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

st.title("Кейс 05: прайсы из HTML")
try:
    shown = FOLDER.relative_to(ROOT)
except ValueError:
    shown = FOLDER
st.caption(f"Каталог: {shown}")

if state == "empty":
    st.info("Не готово: данных пока нет.")
elif state == "historical":
    st.warning("HISTORICAL: старый расчёт")
elif state == "provisional":
    st.warning("PROVISIONAL: промежуточный расчёт")
elif state == "final":
    st.success("финальный расчёт")
else:
    st.warning("Нет манифеста финального расчёта")

USABLE = state in {"historical", "provisional", "final"}


def all_values(column, *tables):
    values = set()
    for table in tables:
        if column in table.columns:
            values.update(table[column].dropna().astype(str))
    return sorted(values)


site_options = all_values("site_id", gold, by_site, errors, archive)
site_ids = st.sidebar.multiselect("Сайты", site_options, site_options)
method_options = all_values("method", summary, by_site, errors, benchmarks, restarts)
methods = st.sidebar.multiselect("Методы", method_options, method_options)
split_option = st.sidebar.radio("Выборка", ["Все", "train", "holdout"])


def filtered(table):
    if table.empty:
        return table
    if "site_id" in table.columns:
        table = table[table["site_id"].astype(str).isin(site_ids)]
    if "method" in table.columns:
        table = table[table["method"].astype(str).isin(methods)]
    if split_option != "Все" and "split" in table.columns:
        table = table[table["split"].astype(str) == split_option]
    return table


def show_table(table, empty_message):
    if table.empty:
        st.info(empty_message)
    else:
        st.dataframe(table, width="stretch", hide_index=True)


tabs = st.tabs(["Архив", "Качество", "Ошибки", "Производительность", "Эталон"])

with tabs[0]:
    table = filtered(archive)
    if table.empty:
        st.info("Нет данных по архиву.")
    else:
        st.write(f"Сохранено HTML: {int(table['downloaded'].sum())} | выбрано разделов: {int(table['selected'].sum())}")
        st.dataframe(table, width="stretch", hide_index=True)

with tabs[1]:
    if not USABLE:
        st.info("Не готово: метрик нет.")
    else:
        st.write("Сводка по методам")
        show_table(filtered(summary), "Нет данных: metrics_summary.csv")
        st.write("По сайтам")
        show_table(filtered(by_site), "Нет данных: metrics_by_site.csv")

with tabs[2]:
    if not USABLE:
        st.info("Не готово: ошибок нет.")
    else:
        table = filtered(errors)
        if table.empty:
            st.info("Нет данных: errors_catalog.csv")
        else:
            error_types = sorted(table["error_type"].dropna().astype(str).unique())
            chosen = st.selectbox("Тип ошибки", ["Все"] + error_types)
            if chosen != "Все":
                table = table[table["error_type"] == chosen]
            if "review_status" in table.columns:
                analyzed = int((table["review_status"] == "source_analyzed").sum())
                reviewed = int((table["review_status"] == "reviewed").sum())
                parts = [f"Ошибок: {len(table)}"]
                if analyzed:
                    parts.append(f"разобрано: {analyzed}")
                if reviewed:
                    parts.append(f"проверено: {reviewed}")
                st.caption(", ".join(parts))
            st.dataframe(table, width="stretch", hide_index=True)

with tabs[3]:
    st.write("Замеры скорости")
    show_table(filtered(benchmarks), "Нет данных: benchmarks.csv")
    st.write("Остановка и возобновление")
    show_table(filtered(restarts), "Нет данных: restart_checks.csv")

with tabs[4]:
    table = filtered(gold)
    if table.empty:
        st.info("Нет данных: gold_standard.csv")
    else:
        st.write(f"Строк: {len(table)} | сайтов: {table['site_id'].nunique()} | страниц: {len(table[['site_id', 'url']].drop_duplicates())}")
        types = table["price_type"].value_counts().rename_axis("price_type").reset_index(name="строк")
        st.dataframe(types, width="stretch", hide_index=True)
        if "labeled_by" in table.columns:
            labelers = table["labeled_by"].value_counts().rename_axis("labeled_by").reset_index(name="строк")
            st.dataframe(labelers, width="stretch", hide_index=True)

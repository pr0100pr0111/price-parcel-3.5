from pathlib import Path
import json
import os
import sys
import zipfile

import pandas as pd
import streamlit as st
from priceparcel.evaluation import summarize_sites

st.set_page_config(page_title="Кейс 05: прайсы", layout="wide")

PROJECT = Path(__file__).resolve().parents[1]


def data_dir_from_args():

    args = sys.argv[1:]
    if "--data-dir" in args:
        i = args.index("--data-dir")
        if i + 1 < len(args):
            return Path(args[i + 1])

    env = os.environ.get("PP_DATA_DIR")
    if env:
        return Path(env)
    return None


FOLDER = (data_dir_from_args() or (PROJECT / "reports" / "final-evaluation-v1")).expanduser().resolve()
GOLD_FILE = FOLDER / "gold_standard.csv"
if not GOLD_FILE.exists():
    GOLD_FILE = PROJECT / "data" / "gold_standard.csv"


def load_csv(folder, name):
    path = folder / name
    if not path.exists():
        return pd.DataFrame()
    try:
        return pd.read_csv(path)
    except Exception as error:
        st.warning(f"{path}: {error}")
        return pd.DataFrame()


def load_json(path):
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as error:
        st.warning(f"{path}: {error}")
        return {}


gold = load_csv(GOLD_FILE.parent, GOLD_FILE.name)
by_site = load_csv(FOLDER, "metrics_by_site.csv")
summary = load_csv(FOLDER, "metrics_summary.csv")
errors = load_csv(FOLDER, "errors_catalog.csv")
benchmarks = load_csv(FOLDER, "benchmarks.csv")
restarts = load_csv(FOLDER, "restart_checks.csv")
def load_archive():
    archive_path = PROJECT / "data" / "archive_320.zip"
    if not archive_path.exists():
        return pd.DataFrame()
    with zipfile.ZipFile(archive_path) as bundle:
        with bundle.open("data/archive.csv") as stream:
            pages = pd.read_csv(stream, encoding="utf-8-sig")
        with bundle.open("data/selected.csv") as stream:
            selected = pd.read_csv(stream, encoding="utf-8-sig")
    pages["selected"] = pages["page_id"].isin(selected["page_id"]).astype(int)
    return pages.groupby(["site_id", "split"], as_index=False).agg(
        downloaded=("page_id", "count"), selected=("selected", "sum"))

archive = load_archive()
manifest = load_json(FOLDER / "evaluation_manifest.json")
build = load_json(FOLDER / "build_manifest.json")

st.title("Кейс 05: извлечение прайсов из HTML")
st.caption(f"Каталог эксперимента: {FOLDER}")

if errors.empty and summary.empty and by_site.empty and not manifest:
    status = "not_ready"
elif "eval-v" in FOLDER.name:
    status = "historical"
elif manifest.get("final_evaluation") is True:
    status = "final"
elif (FOLDER / "PROVISIONAL.txt").exists() or build:
    status = "provisional"
elif manifest:
    status = "unverified"
else:
    status = "not_ready"

if status == "final":
    readiness = manifest.get("final_evidence", {}).get("gold_readiness", {})
    accepted = readiness.get("coordinator_accepted_unverified", [])
    if accepted:
        st.warning("Координатор принял неполные сведения о владельцах сайтов: " + ", ".join(accepted)
                   + ". Юридическая идентичность и отсутствие связей для них не установлены.")
    st.warning("Контрольные сайты просматривались ранее; итоговые метрики не являются первым тестом на невиданном holdout.")

STATUS = {
    "not_ready": "не готово: финального расчёта в этом каталоге нет",
    "historical": "HISTORICAL: старый прогон, не финальная оценка",
    "provisional": "PROVISIONAL: промежуточный прогон, не финальные метрики",
    "final": "финальный расчёт: evaluate --final",
    "unverified": "не готово: нет манифеста финального запуска",
}
if status == "not_ready":
    st.info("Не готово. Соберите результаты: python tools/build_dashboard_inputs.py ... "
            "или укажите каталог: python run_app.py --data-dir ПУТЬ")
elif status in {"historical", "provisional", "unverified"}:
    st.warning(STATUS[status])
elif status == "final":
    st.success(STATUS[status])

if manifest:
    with st.expander("Манифест эксперимента"):
        st.json(manifest)
if build:
    with st.expander("Как собран этот каталог"):
        st.json(build)

USABLE = status in {"historical", "provisional", "final"}


def all_values(column, *tables):
    values = set()
    for table in tables:
        if column in table.columns:
            values.update(table[column].dropna().astype(str))
    return sorted(values)


site_options = all_values("site_id", gold, by_site, errors, archive)
site_ids = st.sidebar.multiselect("Сайты", site_options, site_options)
method_options = all_values("method", by_site, summary, errors, benchmarks, restarts)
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


tabs = st.tabs(["Архив", "Качество", "Ошибки", "Производительность", "Эталон"])

with tabs[0]:
    table = filtered(archive)
    if table.empty:
        st.info("Нет данных: data/archive_stats.csv")
    else:
        col1, col2 = st.columns(2)
        col1.metric("Сохранено HTML", int(table["downloaded"].sum()))
        col2.metric("Выбрано разделов", int(table["selected"].sum()))
        st.dataframe(table, width="stretch", hide_index=True)

with tabs[1]:
    if not USABLE:
        st.info("Не готово: нет метрик финального или промежуточного прогона.")
    else:
        st.markdown("**Метрики по строкам (micro), средние по сайтам (macro) и доля успешных сайтов**")
        selected_sites = filtered(by_site)
        rows = []
        required = {"parser_version", "exact_count", "site_success", "service_name_correct"}
        if required.issubset(selected_sites.columns):
            for (method, version), group in selected_sites.groupby(["method", "parser_version"]):
                rows.extend(summarize_sites(group.to_dict("records"), method, version))
            table = pd.DataFrame(rows)
        elif set(site_ids) == set(site_options):
            st.warning("Старый формат данных не поддерживает пересчёт по сайтам.")
            table = filtered(summary)
        else:
            table = pd.DataFrame()
        if table.empty:
            st.info("Нет данных: metrics_summary.csv")
        else:
            columns = [c for c in ["method", "split", "sites", "precision", "recall", "exact_row_acc",
                                   "exact_row_precision", "exact_row_recall", "macro_precision",
                                   "macro_recall", "macro_exact_row_acc", "parsed_sites_share"]
                       if c in table.columns]
            st.dataframe(table[columns], width="stretch", hide_index=True)
            accuracy_columns = [c for c in ["name_acc", "type_acc", "amount_acc", "amount_max_acc",
                                            "currency_acc", "unit_acc", "cond_acc"] if c in table.columns]
            if accuracy_columns:
                st.markdown("**Точность по полям**")
                st.dataframe(table[["method", "split"] + accuracy_columns], width="stretch", hide_index=True)
            pair_columns = [c for c in [
                "service_name_precision", "service_name_recall", "price_type_precision",
                "price_type_recall", "amount_precision", "amount_recall", "amount_max_precision",
                "amount_max_recall", "currency_precision", "currency_recall", "unit_precision",
                "unit_recall", "condition_precision", "condition_recall"] if c in table.columns]
            if pair_columns:
                st.markdown("**Precision и recall по полям**")
                st.dataframe(table[["method", "split"] + pair_columns], width="stretch", hide_index=True)
        table = filtered(by_site)
        if table.empty:
            st.info("Нет данных: metrics_by_site.csv")
        else:
            columns = [c for c in ["method", "site_id", "split", "tp", "gold_count", "pred_count",
                                   "precision", "recall", "exact_row_acc", "site_success"]
                       if c in table.columns]
            st.dataframe(table[columns], width="stretch", hide_index=True)

with tabs[2]:
    if not USABLE:
        st.info("Не готово: нет каталога ошибок текущего прогона.")
    else:
        table = filtered(errors)
        if table.empty:
            st.info("Нет данных: errors_catalog.csv")
        else:
            error_types = sorted(table["error_type"].dropna().astype(str).unique())
            chosen_type = st.selectbox("Тип ошибки", ["Все"] + error_types)
            if chosen_type != "Все":
                table = table[table["error_type"] == chosen_type]
            if "review_status" in table.columns:
                reviewed = int((table["review_status"] == "reviewed").sum())
                analyzed = int((table["review_status"] == "source_analyzed").sum())
                st.caption(f"Ошибок: {len(table)}, технически разобрано: {analyzed}, отдельно проверено: {reviewed}")
            st.dataframe(table, width="stretch", hide_index=True)

with tabs[3]:
    for title, file_name, table in [("Замеры скорости", "benchmarks.csv", benchmarks),
                                    ("Остановка и возобновление", "restart_checks.csv", restarts)]:
        st.markdown(f"**{title}**")
        table = filtered(table)
        if table.empty:
            st.info(f"Нет данных: {FOLDER / file_name}")
        else:
            st.dataframe(table, width="stretch", hide_index=True)
            if "method" in table.columns:
                st.caption("Методы в файле: " + ", ".join(sorted(table["method"].dropna().astype(str).unique())))

with tabs[4]:
    table = filtered(gold)
    if table.empty:
        st.info("Нет данных: data/gold_standard.csv")
    else:
        col1, col2, col3 = st.columns(3)
        col1.metric("Строк", len(table))
        col2.metric("Сайтов", table["site_id"].nunique())
        col3.metric("Страниц", len(table[["site_id", "url"]].drop_duplicates()))
        types = table["price_type"].value_counts().rename_axis("price_type").reset_index(name="строк")
        st.dataframe(types, width="stretch", hide_index=True)
        if "labeled_by" in table.columns:
            labelers = table["labeled_by"].value_counts().rename_axis("labeled_by").reset_index(name="строк")
            st.dataframe(labelers, width="stretch", hide_index=True)

with st.expander("Ограничения"):
    st.write("Только HTML-таблицы и простые блоки, без PDF и сложного JavaScript. "
             "Контрольные сайты ранее просматривались; независимость holdout не установлена. "
             "Оценка идет по размеченным разделам, результаты за их пределами не оцениваются. "
             "PROVISIONAL и HISTORICAL не годятся для финальной сдачи.")

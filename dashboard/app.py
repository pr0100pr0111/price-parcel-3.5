from pathlib import Path # пути к файлам
import pandas as pd # таблицы
import streamlit as st # дашборд

st.set_page_config(page_title="Кейс 05: прайсы", layout="wide") # настройки страницы

current_script_path = Path(__file__).resolve() # этот файл
dashboard_folder_path = current_script_path.parent # папка dashboard
project_root_folder_path = dashboard_folder_path.parent # корень проекта
data_folder_path = project_root_folder_path / "data" # папка с CSV


def load_csv(file_name): # читаем CSV из data/, если он есть
    file_path = data_folder_path / file_name
    if not file_path.exists():
        return pd.DataFrame() # файла нет - покажем пустую таблицу
    try:
        return pd.read_csv(file_path)
    except Exception as error: # битый файл не должен ронять дашборд
        st.warning(f"{file_name}: {error}")
        return pd.DataFrame()


gold = load_csv("gold_standard.csv")
by_site = load_csv("metrics_by_site.csv")
summary = load_csv("metrics_summary.csv")
errors = load_csv("errors_catalog.csv")
archive = load_csv("archive_stats.csv")
benchmarks = load_csv("benchmarks.csv")
restarts = load_csv("restart_checks.csv")

st.title("Кейс 05: извлечение прайсов из HTML")


def all_values(column, *tables): # все значения колонки из нескольких таблиц
    values = set()
    for table in tables:
        if column in table.columns:
            values.update(table[column].dropna().astype(str))
    return sorted(values)


site_options = all_values("site_id", gold, by_site, errors, archive)
site_ids = st.sidebar.multiselect("Сайты", site_options, site_options)
method_options = all_values("method", by_site, summary, errors)
methods = st.sidebar.multiselect("Методы", method_options, method_options)
split_option = st.sidebar.radio("Выборка", ["Все", "train", "holdout"])


def filtered(table): # применяем фильтры к таблице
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

with tabs[0]: # архив: сколько нашли, скачали и разобрали
    table = filtered(archive)
    if table.empty:
        st.info("Нет данных: data/archive_stats.csv")
    else:
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Найдено", int(table["found_urls"].sum()))
        col2.metric("Скачано", int(table["downloaded"].sum()))
        col3.metric("Разобрано", int(table["parsed"].sum()))
        col4.metric("Отклонено", int(table["rejected"].sum()))
        st.dataframe(table, width="stretch", hide_index=True)

with tabs[1]: # качество методов
    st.markdown("**Метрики по строкам (micro), средние по сайтам (macro) и доля успешных сайтов**")
    table = filtered(summary)
    if table.empty:
        st.info("Нет данных: data/metrics_summary.csv")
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
        st.info("Нет данных: data/metrics_by_site.csv")
    else:
        columns = [c for c in ["method", "site_id", "split", "tp", "gold_count", "pred_count",
                               "precision", "recall", "exact_row_acc", "site_success"]
                   if c in table.columns]
        st.dataframe(table[columns], width="stretch", hide_index=True)

with tabs[2]: # ошибки
    table = filtered(errors)
    if table.empty:
        st.info("Нет данных: data/errors_catalog.csv")
    else:
        error_types = sorted(table["error_type"].dropna().astype(str).unique())
        chosen_type = st.selectbox("Тип ошибки", ["Все"] + error_types)
        if chosen_type != "Все":
            table = table[table["error_type"] == chosen_type]
        if "review_status" in table.columns:
            reviewed = int((table["review_status"] == "reviewed").sum())
            st.caption(f"Ошибок: {len(table)}, разобрано: {reviewed}")
        st.dataframe(table, width="stretch", hide_index=True)

with tabs[3]: # производительность
    for title, file_name, table in [("Замеры скорости", "benchmarks.csv", benchmarks),
                                    ("Остановка и возобновление", "restart_checks.csv", restarts)]:
        st.markdown(f"**{title}**")
        table = filtered(table)
        if table.empty:
            st.info(f"Нет данных: data/{file_name}")
        else:
            st.dataframe(table, width="stretch", hide_index=True)

with tabs[4]: # эталон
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
             "Holdout не используется для настройки правил. "
             "Оценка идет по размеченным разделам, результаты за их пределами не оцениваются.")

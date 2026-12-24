
from pathlib import Path
import json
import os
import sys
import zipfile

import pandas as pd
import streamlit as st

st.set_page_config(page_title="Кейс 05: A и B", layout="wide")

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

# В рабочей копии с локальной SQLite используем выгрузку из неё.
# Если базы нет, дашборд читает файлы прямо из репозитория.
try:
    from priceparcel.store import export, logical as store_logical
    ROOT = export()
    def logical(path, folder=None):
        return store_logical(path, ROOT if folder is None else folder)
except (Exception, SystemExit):
    ROOT = REPO_ROOT
    def logical(path, folder=None):
        return Path(path).expanduser().resolve()

METHOD_LABEL = {"regex": "A · regex", "html": "B · HTML"}
SHORT_LABEL = {"regex": "A", "html": "B"}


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


def benchmark_site_count():
    path = ROOT / "data" / "archive_320.zip"
    if not path.exists():
        return None
    with zipfile.ZipFile(path) as bundle:
        queue = pd.read_csv(bundle.open("data/benchmark_queue.csv"), encoding="utf-8-sig")
    if "site_id" not in queue.columns:
        return None
    return queue["site_id"].nunique()


def pct(value):
    if pd.isna(value):
        return "—"
    return f"{float(value) * 100:.1f}%"


def whole(value):
    if pd.isna(value):
        return "—"
    return f"{int(value):,}".replace(",", " ")


def row_for(table, method, split):
    if table.empty:
        return None
    rows = table[(table["method"].astype(str) == method) & (table["split"].astype(str) == split)]
    return rows.iloc[0] if not rows.empty else None


def method_name(value):
    return METHOD_LABEL.get(str(value), str(value))


def error_group(value):
    value = str(value)
    if value == "missed_row":
        return "не нашёл строку"
    if value == "extra_or_duplicate_row":
        return "лишняя / дубль"
    if value == "condition":
        return "условие"
    if "service_name" in value:
        return "название / поля"
    return "цена / тип"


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

st.title("Кейс 05: A и B — два парсера на одних данных")
try:
    shown = FOLDER.relative_to(ROOT)
except ValueError:
    shown = FOLDER
st.caption(f"Каталог: {shown} | {STATE_TEXT[state]}")

if state == "empty":
    st.info("Данных нет: финального расчёта в этом каталоге пока нет.")
    st.stop()

st.markdown(
    "**A** ищет услуги и цены в тексте и регулярными выражениями. "
    "**B** разбирает структуру HTML: таблицы, блоки и повторы. "
    "Эталон, разбиение и правила оценки у них общие — различается только способ извлечения."
)

split_values = []
for table in (summary, by_site):
    if not table.empty and "split" in table.columns:
        split_values.extend(str(x) for x in table["split"].dropna().unique())
ordered_splits = [s for s in ("holdout", "train") if s in set(split_values)]
ordered_splits += sorted(set(split_values) - set(ordered_splits))
if not ordered_splits:
    st.info("Нет данных по выборкам.")
    st.stop()

split = st.radio("Выборка", ordered_splits, horizontal=True)
summary_split = summary[summary["split"].astype(str) == split].copy() if not summary.empty else pd.DataFrame()
sites_split = by_site[by_site["split"].astype(str) == split].copy() if not by_site.empty else pd.DataFrame()
a = row_for(summary, "regex", split)
b = row_for(summary, "html", split)

# Короткий вывод по выбранной выборке.
if a is not None and b is not None:
    st.markdown(
        f"**{split}:** A нашёл {whole(a['pred_count'])} строк из {whole(a['gold_count'])}, "
        f"B — {whole(b['pred_count'])}. "
        f"Точность: A {pct(a['precision'])}, B {pct(b['precision'])}. "
        f"Полнота: A {pct(a['recall'])}, B {pct(b['recall'])}. "
        f"Полностью правильных строк: A {whole(a['exact_count'])}, B {whole(b['exact_count'])}."
    )
    if not sites_split.empty:
        b_zero = sites_split[
            (sites_split["method"].astype(str) == "html") & (sites_split["pred_count"] == 0)
        ]
        if not b_zero.empty:
            where = ", ".join(
                f"{row['site_id']} ({whole(row['gold_count'])} строк)"
                for _, row in b_zero.iterrows()
            )
            st.markdown(f"B не выдал ни одной строки на сайтах: {where}.")

st.subheader("Главные цифры")
if summary_split.empty:
    st.info("Нет данных: metrics_summary.csv")
else:
    rows = []
    for method in ("regex", "html"):
        current = row_for(summary, method, split)
        if current is None:
            continue
        method_sites = sites_split[sites_split["method"].astype(str) == method] if not sites_split.empty else pd.DataFrame()
        success = "—"
        if not method_sites.empty and "site_success" in method_sites.columns:
            success = f"{int(method_sites['site_success'].sum())} / {len(method_sites)}"
        rows.append({
            "Метод": method_name(method),
            "Версия": current.get("parser_version", "—"),
            "Нашёл строк": whole(current["pred_count"]),
            "В эталоне": whole(current["gold_count"]),
            "Точность": pct(current["precision"]),
            "Полнота": pct(current["recall"]),
            "Полностью правильных": f"{whole(current['exact_count'])} / {whole(current['gold_count'])}",
            "Успешных сайтов": success,
        })
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

    chart = pd.DataFrame(
        {
            "Точность": [a["precision"] * 100 if a is not None else None,
                          b["precision"] * 100 if b is not None else None],
            "Полнота": [a["recall"] * 100 if a is not None else None,
                        b["recall"] * 100 if b is not None else None],
            "Полные строки": [a["exact_row_acc"] * 100 if a is not None else None,
                              b["exact_row_acc"] * 100 if b is not None else None],
        },
        index=["A · regex", "B · HTML"],
    )
    st.bar_chart(chart)
    if a is not None and b is not None:
        left, right = st.columns(2)
        with left:
            st.markdown("**A · regex**")
            st.markdown(
                f"- Плюс: шире покрытие — {whole(a['pred_count'])} строк из {whole(a['gold_count'])}.\n"
                f"- Плюс: полнота {pct(a['recall'])}.\n"
                f"- Минус: точность {pct(a['precision'])} — часть найденного неверна.\n"
                f"- Минус: ошибки в полях и условиях; на большом прогоне есть повторы ключей."
            )
        with right:
            st.markdown("**B · HTML**")
            st.markdown(
                f"- Плюс: точность {pct(b['precision'])} на том, что он нашёл.\n"
                f"- Плюс: на знакомой структуре строки совпадают полностью.\n"
                f"- Минус: полнота {pct(b['recall'])} — пропускает новые шаблоны.\n"
                f"- Минус: на 320 разделах ошибок — 132, пустых разделов — 52."
            )

tab_compare, tab_errors, tab_speed, tab_required = st.tabs(
    ["Почему отличаются", "Ошибки", "Скорость и память", "Требования и детали"]
)

with tab_compare:
    st.markdown(
        "Точность отвечает на вопрос «если парсер что-то нашёл, насколько это верно», "
        "полнота — «какую долю эталона он вообще нашёл». Поэтому парсер может быть очень точным "
        "и при этом бесполезным: если он молчит на новых сайтах."
    )

    if sites_split.empty:
        st.info("Нет данных по сайтам.")
    else:
        site_chart = sites_split.pivot(index="site_id", columns="method", values="recall")
        site_chart = site_chart.rename(columns=METHOD_LABEL).fillna(0.0) * 100
        st.write("**Полнота по сайтам, %**")
        st.bar_chart(site_chart)

        site_rows = []
        for site_id in sorted(sites_split["site_id"].astype(str).unique()):
            current = sites_split[sites_split["site_id"].astype(str) == site_id]
            a_row = current[current["method"].astype(str) == "regex"]
            b_row = current[current["method"].astype(str) == "html"]
            gold_value = int(current.iloc[0]["gold_count"])
            site_rows.append({
                "Сайт": site_id,
                "В эталоне": gold_value,
                "A: нашёл": int(a_row.iloc[0]["pred_count"]) if not a_row.empty else None,
                "A: полнота": pct(a_row.iloc[0]["recall"]) if not a_row.empty else "—",
                "B: нашёл": int(b_row.iloc[0]["pred_count"]) if not b_row.empty else None,
                "B: полнота": pct(b_row.iloc[0]["recall"]) if not b_row.empty else "—",
            })
        site_table = pd.DataFrame(site_rows).sort_values("B: полнота")
        st.dataframe(site_table, width="stretch", hide_index=True)

    if a is not None and b is not None:
        field_rows = []
        for column, label in (
            ("name_acc", "Название"),
            ("type_acc", "Тип цены"),
            ("amount_acc", "Сумма"),
            ("amount_max_acc", "Верхняя граница"),
            ("currency_acc", "Валюта"),
            ("unit_acc", "Единица"),
            ("cond_acc", "Условия"),
        ):
            field_rows.append({
                "Поле": label,
                "A": float(a[column]) * 100,
                "B": float(b[column]) * 100,
            })
        st.write("**Полнота по полям, %**")
        st.bar_chart(pd.DataFrame(field_rows).set_index("Поле"))

with tab_errors:
    if errors.empty:
        st.info("Нет данных: errors_catalog.csv")
    else:
        split_lookup = {}
        if not by_site.empty:
            mapping = by_site[["site_id", "split"]].drop_duplicates()
            split_lookup = dict(zip(mapping["site_id"].astype(str), mapping["split"].astype(str)))
        current_errors = errors.copy()
        current_errors["split"] = current_errors["site_id"].astype(str).map(split_lookup)
        split_errors = current_errors[current_errors["split"].astype(str) == split].copy()
        if split_errors.empty:
            st.info("На этой выборке ошибок в каталоге нет.")
        else:
            st.markdown(
                "Здесь ошибка — это не только неверная цена, но и пропущенная строка: "
                "если парсер не нашёл услугу, он тоже ошибся."
            )
            split_errors["Группа"] = split_errors["error_type"].map(error_group)
            error_chart = (
                split_errors.groupby(["method", "Группа"]).size().unstack(fill_value=0)
                .rename(index=METHOD_LABEL)
            )
            st.write("**Ошибки по типам**")
            st.bar_chart(error_chart)

            counts = split_errors.groupby("method").size()
            missed = split_errors[split_errors["error_type"] == "missed_row"].groupby("method").size()
            ordered_methods = [m for m in ("regex", "html") if m in counts.index]
            parts = []
            for method in ordered_methods:
                parts.append(f"{method_name(method)} — {int(counts[method])} (пропущено строк: {int(missed.get(method, 0))})")
            st.caption("На этой выборке ошибок: " + "; ".join(parts) + ".")

            choice_method = st.selectbox(
                "Метод",
                [m for m in ("regex", "html") if m in set(split_errors["method"].astype(str))],
                format_func=method_name,
            )
            type_options = ["Все"] + sorted(split_errors["error_type"].dropna().astype(str).unique())
            choice_type = st.selectbox("Тип ошибки", type_options)
            detail = split_errors[split_errors["method"].astype(str) == choice_method]
            if choice_type != "Все":
                detail = detail[detail["error_type"].astype(str) == choice_type]
            wanted = [c for c in ["site_id", "row_order", "error_type", "raw_text", "root_cause",
                                  "import_impact", "review_status"] if c in detail.columns]
            st.dataframe(detail[wanted], width="stretch", hide_index=True)
            st.caption(f"Разобрано: {int((errors['review_status'] == 'source_analyzed').sum())} из {len(errors)} записей.")

with tab_speed:
    if benchmarks.empty:
        st.info("Нет данных: benchmarks.csv")
    elif not {"volume_pages", "method", "workers", "seconds"} <= set(benchmarks.columns):
        st.dataframe(benchmarks, width="stretch", hide_index=True)
    else:
        bench = benchmarks.copy()
        bench["Подпись"] = bench.apply(
            lambda row: f"{SHORT_LABEL.get(str(row['method']), row['method'])}, {int(row['workers'])} проц.",
            axis=1,
        )
        st.write("**Время работы, секунды**")
        time_chart = bench.pivot_table(index="volume_pages", columns="Подпись", values="seconds", aggfunc="mean")
        st.line_chart(time_chart)

        memory_column = "peak_rss_mib" if "peak_rss_mib" in bench.columns else "peak_ram_mb"
        if memory_column in bench.columns:
            st.write("**Память, МиБ**")
            memory_chart = bench.pivot_table(index="volume_pages", columns="Подпись", values=memory_column, aggfunc="mean")
            st.line_chart(memory_chart)

        max_volume = int(bench["volume_pages"].max())
        final_bench = bench[bench["volume_pages"] == max_volume].copy()
        show_columns = [c for c in ["method", "workers", "seconds", "peak_rss_mib", "peak_ram_mb",
                                   "pages_per_sec", "rows", "pages_with_prices", "errors", "empty_pages"]
                        if c in final_bench.columns]
        st.write(f"**На {max_volume} разделах**")
        st.dataframe(final_bench[show_columns], width="stretch", hide_index=True)

        if all(c in final_bench.columns for c in ("seconds", "pages_with_prices", "errors", "empty_pages")):
            a1 = final_bench[(final_bench["method"].astype(str) == "regex") & (final_bench["workers"] == 1)]
            a2 = final_bench[(final_bench["method"].astype(str) == "regex") & (final_bench["workers"] == 2)]
            b1 = final_bench[(final_bench["method"].astype(str) == "html") & (final_bench["workers"] == 1)]
            b2 = final_bench[(final_bench["method"].astype(str) == "html") & (final_bench["workers"] == 2)]
            if not a1.empty and not b1.empty and not a2.empty and not b2.empty:
                st.markdown(
                    f"На {max_volume} разделах A быстрее: {a1.iloc[0]['seconds']:.1f} против {b1.iloc[0]['seconds']:.1f} с "
                    f"в одном процессе и {a2.iloc[0]['seconds']:.1f} против {b2.iloc[0]['seconds']:.1f} с в двух. "
                    f"Цену удалось извлечь на {int(a1.iloc[0]['pages_with_prices'])} разделах A и "
                    f"{int(b1.iloc[0]['pages_with_prices'])} разделах B. "
                    f"У B: ошибок — {int(b1.iloc[0]['errors'])}, пустых разделов — {int(b1.iloc[0]['empty_pages'])}."
                )

        if not restarts.empty and "identical" in restarts.columns:
            st.write("**Остановка и возобновление**")
            restart_columns = [c for c in ["method", "volume_pages", "mode", "losses", "extra_rows",
                                            "duplicate_keys", "added_duplicate_keys", "identical", "rows"]
                               if c in restarts.columns]
            st.dataframe(restarts[restart_columns], width="stretch", hide_index=True)
            st.caption(
                f"Все проверки совпали: {bool(restarts['identical'].all())}; "
                f"потерь: {int(restarts['losses'].sum()) if 'losses' in restarts.columns else '—'}."
            )

with tab_required:
    review = manifest.get("final_evidence", {}).get("independent_review", {})
    archive_pages = int(archive["downloaded"].sum()) if not archive.empty and "downloaded" in archive.columns else None
    archive_sections = int(archive["selected"].sum()) if not archive.empty and "selected" in archive.columns else None
    archive_sites = archive["site_id"].nunique() if not archive.empty and "site_id" in archive.columns else None
    gold_sites = gold["site_id"].nunique() if not gold.empty and "site_id" in gold.columns else None
    gold_sections_count = len(gold[["site_id", "section_name"]].drop_duplicates()) if not gold.empty and {"site_id", "section_name"} <= set(gold.columns) else None
    gold_pages = len(gold[["site_id", "url"]].drop_duplicates()) if {"site_id", "url"} <= set(gold.columns) else None
    split_counts = gold["split"].value_counts().to_dict() if not gold.empty and "split" in gold.columns else {}
    reviewed = review.get("reviewed_rows")
    total_reviewed = review.get("final_rows", len(gold) if not gold.empty else None)
    reviewed_text = "—"
    if reviewed is not None and total_reviewed:
        reviewed_text = f"{reviewed} / {total_reviewed} = {reviewed / total_reviewed * 100:.2f}%"
    analyzed_errors = int((errors["review_status"] == "source_analyzed").sum()) if not errors.empty and "review_status" in errors.columns else None
    volumes = sorted(int(x) for x in benchmarks["volume_pages"].dropna().unique()) if not benchmarks.empty and "volume_pages" in benchmarks.columns else []
    workers = sorted(int(x) for x in benchmarks["workers"].dropna().unique()) if not benchmarks.empty and "workers" in benchmarks.columns else []
    repeats = int(benchmarks["repeats"].max()) if not benchmarks.empty and "repeats" in benchmarks.columns else None

    requirements = [
        ("Архив", f"{archive_pages} HTML · {archive_sections} разделов · {archive_sites} site_id"),
        ("Эталон", f"{len(gold)} строк · {gold_sections_count} разделов · {gold_pages} URL · {gold_sites} сайтов"),
        ("Train / holdout", f"{split_counts.get('train', '—')} / {split_counts.get('holdout', '—')}"),
        ("Сверка 25%", f"{reviewed_text}; проверяющих: {len(review.get('reviewers', []))}; расхождений: {review.get('disagreements', '—')}"),
        ("Ошибки", f"{len(errors)} в каталоге; разобрано: {analyzed_errors}"),
        ("Big Data", f"{max(volumes) if volumes else '—'} разделов; {benchmark_site_count() or '—'} сайтов; объёмы: {', '.join(map(str, volumes)) or '—'}; "
                     f"процессов: {', '.join(map(str, workers)) or '—'}; повторов: {repeats if repeats is not None else '—'}"),
    ]
    st.markdown("**Что требовалось по кейсу — и что получилось**")
    st.dataframe(pd.DataFrame(requirements, columns=["Требование", "Факт"]), width="stretch", hide_index=True)

    with st.expander("Сырые метрики по методам"):
        st.dataframe(summary, width="stretch", hide_index=True)
    with st.expander("Метрики по сайтам"):
        st.dataframe(by_site, width="stretch", hide_index=True)
    if not gold.empty and "price_type" in gold.columns:
        with st.expander("Эталон по типам цен"):
            types = gold["price_type"].value_counts().rename_axis("price_type").reset_index(name="строк")
            st.dataframe(types, width="stretch", hide_index=True)

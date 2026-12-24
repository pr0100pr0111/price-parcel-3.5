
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
YANDEX_RED = "#FC3F1D"
YANDEX_YELLOW = "#F2C200"
CHART_COLORS = [YANDEX_RED, YANDEX_YELLOW]
SPEED_COLORS = {
    "A, 1 процесс": "#FC3F1D",
    "A, 2 процесса": "#F59A8C",
    "B, 1 процесс": "#F2C200",
    "B, 2 процесса": "#B58B00",
}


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
        return "Не нашёл строку"
    if value == "extra_or_duplicate_row":
        return "Лишняя / дубль"
    if value == "condition":
        return "Условие"
    if "service_name" in value:
        return "Название / поля"
    return "Цена / тип"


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


def benchmark_at_max(method, workers, column):
    if benchmarks.empty or not {"volume_pages", "method", "workers", column} <= set(benchmarks.columns):
        return None
    rows = benchmarks[
        (benchmarks["method"].astype(str) == method)
        & (benchmarks["workers"] == workers)
    ]
    if rows.empty:
        return None
    return rows.loc[rows["volume_pages"].idxmax(), column]


max_bench_volume = (
    int(benchmarks["volume_pages"].max())
    if not benchmarks.empty and "volume_pages" in benchmarks.columns
    else None
)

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

st.title("Дашборд кейса 05: сравнение и анализ работы двух парсеров на одних данных")
st.markdown(
    """
    <style>
    #MainMenu {visibility: hidden;}
    [data-testid="stToolbar"] {visibility: hidden;}
    header[data-testid="stHeader"] {background: transparent;}
    h1 { color: #FC3F1D; }
    </style>
    """,
    unsafe_allow_html=True,
)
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

st.markdown("**Как читать цифры**")
left_help, right_help = st.columns(2)
with left_help:
    st.markdown(
        "- **Эталон** — ручная разметка, с которой сравниваем парсеры.\n"
        "- **Точность** — из найденных строк доля правильных: 90% = 9 из 10 найденных верны.\n"
        "- **Полнота** — из строк эталона доля найденных: 75% = парсер нашёл 3/4 эталонных строк."
    )
with right_help:
    st.markdown(
        "- **Строк в разметке** — сколько эталонных строк на сайте или в выборке.\n"
        "- **Полные строки** — все поля совпали: название, тип, сумма, валюта, единица, условие.\n"
        "- **Успешный сайт** — по полным строкам полнота ≥ 80% и точность ≥ 90%."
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
            "Нашёл строк": whole(current["pred_count"]),
            "Строк в разметке": whole(current["gold_count"]),
            "Точность": pct(current["precision"]),
            "Полнота": pct(current["recall"]),
            "Полные строки": f"{whole(current['exact_count'])} / {whole(current['gold_count'])}",
            "Сайтов по порогу": success,
        })
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
    st.caption("«Нашёл строк» — сколько строк вернул парсер. «Строк в разметке» — сколько строк эталона на этой выборке. Точность считается от найденных, полнота — от разметки.")

    chart = pd.DataFrame(
        {
            "A · regex": [
                a["precision"] * 100 if a is not None else None,
                a["recall"] * 100 if a is not None else None,
                a["exact_row_acc"] * 100 if a is not None else None,
            ],
            "B · HTML": [
                b["precision"] * 100 if b is not None else None,
                b["recall"] * 100 if b is not None else None,
                b["exact_row_acc"] * 100 if b is not None else None,
            ],
        },
        index=["Точность", "Полнота", "Полные строки"],
    )
    st.bar_chart(chart, color=CHART_COLORS, x_label="Метрика", y_label="Процент")
    st.caption("Точность и полнота — в процентах; «полные строки» — доля строк, где совпали все поля.")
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
            b_extra = ""
            if max_bench_volume is not None:
                b_errors = benchmark_at_max("html", 1, "errors")
                b_empty = benchmark_at_max("html", 1, "empty_pages")
                if b_errors is not None and b_empty is not None:
                    b_extra = (
                        f"\n- Минус: на {max_bench_volume} разделах ошибок — {int(b_errors)}, "
                        f"пустых разделов — {int(b_empty)}."
                    )
            st.markdown(
                f"- Плюс: точность {pct(b['precision'])} на том, что он нашёл.\n"
                f"- Плюс: на знакомой структуре строки совпадают полностью.\n"
                f"- Минус: полнота {pct(b['recall'])} — пропускает новые шаблоны."
                f"{b_extra}"
            )

tab_compare, tab_errors, tab_speed, tab_required = st.tabs(
    ["Почему отличаются", "Ошибки", "Скорость и память", "Требования и детали"]
)

with tab_compare:
    st.markdown(
        "Полнота показывает, сколько эталона парсер вообще нашёл. Поэтому парсер может быть очень точным "
        "и при этом бесполезным: если он молчит на новых сайтах, точность не спасает."
    )

    st.markdown("**Что происходит внутри**")
    inside_a, inside_b = st.columns(2)
    with inside_a:
        st.markdown(
            "**A · regex**\n\n"
            "- BeautifulSoup разбирает HTML на таблицы, блоки и строки.\n"
            "- Зачёркнутые старые цены отбрасываются; заголовки и сноски собираются отдельно.\n"
            "- Цены и типы ищутся шаблонами по тексту: «от», «до», диапазон, «бесплатно», «по запросу».\n"
            "- Нормализация приводит валюту, единицы, варианты и условия к общему виду.\n"
            "- Не зависит от CSS-классов и конкретной таблицы — поэтому хорошо находит новые сайты, "
            "но иногда цепляет лишнее."
        )
    with inside_b:
        st.markdown(
            "**B · HTML**\n\n"
            "- BeautifulSoup и CSS-селектор локатора находят нужную таблицу или блок.\n"
            "- Строки превращаются в поля по заголовкам; для части нестандартных блоков есть отдельные селекторы под сайт.\n"
            "- Дальше — та же нормализация цен, вариантов и условий.\n"
            "- Если таблица или селектор не совпал с вёрсткой, B возвращает 0 строк или ошибку страницы.\n"
            "- Поэтому B силён на знакомых шаблонах, но не покрывает новые сайты."
        )

    if sites_split.empty:
        st.info("Нет данных по сайтам.")
    else:
        site_chart = sites_split.pivot(index="site_id", columns="method", values="recall")
        site_chart = site_chart.rename(columns=METHOD_LABEL).fillna(0.0) * 100
        st.write("**Полнота по сайтам, %**")
        st.bar_chart(site_chart, color=CHART_COLORS, x_label="Сайт", y_label="Полнота, %")
        st.caption("Столбик — доля эталонных строк, которую парсер нашёл на сайте. 0% значит, что он не нашёл там ни одной строки.")

        site_rows = []
        for site_id in sorted(sites_split["site_id"].astype(str).unique()):
            current = sites_split[sites_split["site_id"].astype(str) == site_id]
            a_row = current[current["method"].astype(str) == "regex"]
            b_row = current[current["method"].astype(str) == "html"]
            gold_value = int(current.iloc[0]["gold_count"])
            site_rows.append({
                "Сайт": site_id,
                "Строк в разметке": gold_value,
                "A: нашёл": int(a_row.iloc[0]["pred_count"]) if not a_row.empty else None,
                "A: полнота": pct(a_row.iloc[0]["recall"]) if not a_row.empty else "—",
                "B: нашёл": int(b_row.iloc[0]["pred_count"]) if not b_row.empty else None,
                "B: полнота": pct(b_row.iloc[0]["recall"]) if not b_row.empty else "—",
            })
        site_table = pd.DataFrame(site_rows).sort_values("B: полнота")
        st.dataframe(site_table, width="stretch", hide_index=True)
        st.caption("«Строк в разметке» — эталонные строки сайта; «нашёл» — сколько вернул парсер; полнота — доля эталона. Ноль у B — он не нашёл знакомую структуру.")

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
        st.bar_chart(pd.DataFrame(field_rows).set_index("Поле"), color=CHART_COLORS, x_label="Поле", y_label="Полнота, %")
        st.caption("Какую долю эталонных значений поля парсер нашёл. Например, 100% по «Сумме» — суммы найдены во всех эталонных строках.")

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
                split_errors.groupby(["Группа", "method"]).size().unstack(fill_value=0)
                .rename(columns=METHOD_LABEL)
            )
            st.write("**Ошибки по типам**")
            st.bar_chart(error_chart, color=CHART_COLORS, x_label="Тип ошибки", y_label="Ошибок")
            st.caption("Одна запись — одна ошибка каталога: пропуск строки, лишняя строка или неверный набор полей. Сравнивай типы, а не только общее число.")

            counts = split_errors.groupby("method").size()
            missed = split_errors[split_errors["error_type"] == "missed_row"].groupby("method").size()
            ordered_methods = [m for m in ("regex", "html") if m in counts.index]
            parts = []
            for method in ordered_methods:
                parts.append(f"{method_name(method)} — {int(counts[method])} (пропущено строк: {int(missed.get(method, 0))})")
            st.caption("На этой выборке ошибок: " + "; ".join(parts) + ".")

            st.write("**Реальные ошибки**")
            st.caption("Это фактические записи из errors_catalog.csv, а не примеры и не агрегаты. Одна запись — одна ошибка парсера.")
            method_options = ["Все"] + [m for m in ("regex", "html") if m in set(split_errors["method"].astype(str))]
            choice_method = st.selectbox(
                "Парсер",
                method_options,
                format_func=lambda m: "Все" if m == "Все" else method_name(m),
            )
            type_options = ["Все"] + sorted(split_errors["error_type"].dropna().astype(str).unique())
            choice_type = st.selectbox("Тип ошибки", type_options)
            detail = split_errors.copy()
            if choice_method != "Все":
                detail = detail[detail["method"].astype(str) == choice_method]
            if choice_type != "Все":
                detail = detail[detail["error_type"].astype(str) == choice_type]
            wanted = [c for c in ["site_id", "row_order", "error_type", "raw_text", "root_cause",
                                  "import_impact", "review_status"] if c in detail.columns]
            detail_view = detail[wanted].rename(columns={
                "site_id": "Сайт",
                "row_order": "Строка",
                "error_type": "Тип ошибки",
                "raw_text": "Текст из HTML",
                "root_cause": "Причина",
                "import_impact": "Что будет при импорте",
                "review_status": "Разбор",
            })
            if "Разбор" in detail_view.columns:
                detail_view["Разбор"] = detail_view["Разбор"].map({
                    "source_analyzed": "разобрано",
                    "pending": "ещё не разобрано",
                    "reviewed": "проверено",
                }).fillna(detail_view["Разбор"])
            st.dataframe(detail_view, width="stretch", hide_index=True)
            st.caption(
                f"Показано {len(detail_view)} из {len(split_errors)} ошибок этой выборки. "
                "«Причина» и «Что будет при импорте» заполнены у разобранных записей."
            )

            st.markdown("**Когда можно импортировать прайс?**")
            criteria = pd.DataFrame(
                [
                    [
                        "Источник и раздел",
                        "URL, раздел, владелец и сохранённый HTML подтверждены; раздел входит в проверенный набор",
                        "Нет подтверждения или незнакомая вёрстка — ручная проверка",
                    ],
                    [
                        "Название и тип цены",
                        "Название и тип (exact / from / range / free / cond_free / missing) валидны",
                        "Название склеено, тип неизвестен или противоречит HTML — ручная проверка",
                    ],
                    [
                        "Сумма, валюта, единица",
                        "amount, amount_max, currency и unit заполнены по контракту",
                        "Нет валюты, сумма потеряна, range без границ или подозрительная сумма — ручная проверка",
                    ],
                    [
                        "Условия и сноски",
                        "Условие и бесплатность перенесены в condition",
                        "Условие потеряно, конфликтует или относится к другой строке — ручная проверка",
                    ],
                    [
                        "Дубли и лишние строки",
                        "Нет повторов ключа, лишних строк и пропусков",
                        "Повтор ключа, лишняя строка или пропуск — ручная проверка",
                    ],
                    [
                        "Проверенный шаблон",
                        "Строки прошли валидацию полей; шаблон уже проверен",
                        "Новый шаблон или пустой раздел — ручная проверка",
                    ],
                ],
                columns=["Критерий", "Можно импортировать", "Когда нужна ручная проверка"],
            )
            st.dataframe(criteria, width="stretch", hide_index=True)
            st.caption("Критерии — из раздела «Ошибки и решение об импорте» итогового отчёта; автоматический импорт всего прайса ими не обоснован.")

            if a is not None and b is not None:
                total = int(a["gold_count"])
                exact_a = int(a["exact_count"])
                exact_b = int(b["exact_count"])
                if exact_a == exact_b:
                    summary = (
                        f"**Итог по выборке {split}.** Оба метода полностью корректно извлекли "
                        f"{exact_a} из {total} предложений ({pct(a['exact_row_recall'])})."
                    )
                else:
                    summary = (
                        f"**Итог по выборке {split}.** Полностью корректных строк: "
                        f"A — {exact_a} из {total} ({pct(a['exact_row_recall'])}), "
                        f"B — {exact_b} из {total} ({pct(b['exact_row_recall'])})."
                    )
                if b["exact_row_precision"] > a["exact_row_precision"]:
                    precision = (
                        f"Точность полностью корректных строк выше у B: "
                        f"{pct(b['exact_row_precision'])} против {pct(a['exact_row_precision'])}. "
                    )
                elif a["exact_row_precision"] > b["exact_row_precision"]:
                    precision = (
                        f"Точность полностью корректных строк выше у A: "
                        f"{pct(a['exact_row_precision'])} против {pct(b['exact_row_precision'])}. "
                    )
                else:
                    precision = f"Точность полностью корректных строк одинаковая: {pct(a['exact_row_precision'])}. "
                if a["pred_count"] > b["pred_count"]:
                    coverage = f"A извлекает больше строк: {whole(a['pred_count'])} против {whole(b['pred_count'])}. "
                elif b["pred_count"] > a["pred_count"]:
                    coverage = f"B извлекает больше строк: {whole(b['pred_count'])} против {whole(a['pred_count'])}. "
                else:
                    coverage = f"Оба метода вернули по {whole(a['pred_count'])} строк. "
                if b["exact_row_recall"] + 0.01 < a["exact_row_recall"]:
                    recall_note = (
                        f"B пропускает больше полностью корректных строк: полнота "
                        f"{pct(b['exact_row_recall'])} против {pct(a['exact_row_recall'])} у A. "
                    )
                elif a["exact_row_recall"] + 0.01 < b["exact_row_recall"]:
                    recall_note = (
                        f"A пропускает больше полностью корректных строк: полнота "
                        f"{pct(a['exact_row_recall'])} против {pct(b['exact_row_recall'])} у B. "
                    )
                else:
                    recall_note = f"Полнота полностью корректных строк одинаковая: {pct(a['exact_row_recall'])}. "
                st.markdown(
                    summary + " " + precision + coverage + recall_note
                    + "Автоматический импорт всего прайса без дополнительной проверки не рекомендуется. "
                    "Для проверенных шаблонов возможен выборочный импорт после валидации полей."
                )
            else:
                st.info("Недостаточно метрик, чтобы сформулировать итог по выбранной выборке.")

            explained = split_errors[
                split_errors["root_cause"].fillna("").astype(str).str.strip().ne("")
            ].copy()
            specs = [
                (
                    "Сумма потеряна без валюты",
                    explained["error_type"].astype(str).str.contains("amount", na=False)
                    & explained["error_type"].astype(str).str.contains("currency", na=False)
                    & (explained["method"].astype(str) == "regex"),
                ),
                (
                    "Услуги не найдены в нестандартном HTML-блоке",
                    (explained["method"].astype(str) == "html")
                    & (explained["error_type"].astype(str) == "missed_row")
                    & explained["root_cause"].astype(str).str.contains(
                        "BLOCK_FIELDS|page_error", case=False, regex=True, na=False
                    ),
                ),
                (
                    "Условие или бесплатность потеряны",
                    explained["error_type"].astype(str).str.contains("condition", na=False)
                    | explained["root_cause"].astype(str).str.contains(
                        "услов|сноск|price-note|бесплат", case=False, regex=True, na=False
                    ),
                ),
            ]
            examples = []
            used = set()
            for label, mask in specs:
                candidates = explained[mask & ~explained.index.isin(used)]
                if not candidates.empty:
                    row = candidates.iloc[0]
                    used.add(row.name)
                    examples.append((label, row))
            for _, row in explained[~explained.index.isin(used)].iterrows():
                if len(examples) >= 3:
                    break
                examples.append(("Другой пример", row))
                used.add(row.name)

            if examples:
                st.markdown("**Почему это важно: реальные примеры**")
                example_rows = []
                for label, row in examples[:3]:
                    raw = str(row.get("raw_text", "")).replace("\n", " ").strip()
                    if len(raw) > 120:
                        raw = raw[:117] + "..."
                    cause = str(row.get("root_cause", "")).strip()
                    impact = str(row.get("import_impact", "")).strip()
                    why = cause
                    if impact and impact.casefold() != "nan":
                        why = f"{why} → {impact}" if why else impact
                    if len(why) > 260:
                        why = why[:257] + "..."
                    example_rows.append({
                        "Что случилось": label,
                        "Пример": f"{method_name(row['method'])} · {row['site_id']} · строка {row['row_order']}: «{raw}»",
                        "Почему нужна проверка": why,
                    })
                st.dataframe(pd.DataFrame(example_rows), width="stretch", hide_index=True)
                st.caption("Примеры взяты из errors_catalog.csv: только записи, у которых уже заполнена причина.")
            else:
                st.info("В этой выборке нет разобранных ошибок с причиной.")

with tab_speed:
    if benchmarks.empty:
        st.info("Нет данных: benchmarks.csv")
    elif not {"volume_pages", "method", "workers", "seconds"} <= set(benchmarks.columns):
        st.dataframe(benchmarks, width="stretch", hide_index=True)
    else:
        bench = benchmarks.copy()
        bench["Подпись"] = bench.apply(
            lambda row: f"{SHORT_LABEL.get(str(row['method']), row['method'])}, "
                        f"{int(row['workers'])} {'процесс' if int(row['workers']) == 1 else 'процесса'}",
            axis=1,
        )
        speed_order = ["A, 1 процесс", "A, 2 процесса", "B, 1 процесс", "B, 2 процесса"]
        st.markdown("**Как мерили**")
        bench_volumes = " / ".join(str(int(v)) for v in sorted(bench["volume_pages"].unique()))
        bench_workers = " и ".join(str(int(v)) for v in sorted(bench["workers"].unique()))
        bench_repeats = int(bench["repeats"].max()) if "repeats" in bench.columns else "—"
        st.markdown(
            f"- {int(bench['volume_pages'].max())} реальных разделов с {benchmark_site_count() or '—'} сайтов; "
            f"объёмы {bench_volumes}; процессов: {bench_workers}; повторов: {bench_repeats}.\n"
            "- Время включает запуск, чтение и хэширование HTML, извлечение, checkpoint и запись CSV. "
            "Память — пик RSS, суммарно по процессам."
        )
        st.write("**Время работы, секунды**")
        time_chart = bench.pivot_table(index="volume_pages", columns="Подпись", values="seconds", aggfunc="mean")
        time_chart = time_chart[[c for c in speed_order if c in time_chart.columns]]
        st.line_chart(time_chart, color=[SPEED_COLORS[c] for c in time_chart.columns], x_label="Разделов", y_label="Секунды")
        st.caption("Точка — медиана трёх повторов; ниже — быстрее. Для каждого парсера две линии: 1 и 2 процесса.")

        memory_column = "peak_rss_mib" if "peak_rss_mib" in bench.columns else "peak_ram_mb"
        if memory_column in bench.columns:
            st.write("**Память, МиБ**")
            memory_chart = bench.pivot_table(index="volume_pages", columns="Подпись", values=memory_column, aggfunc="mean")
            memory_chart = memory_chart[[c for c in speed_order if c in memory_chart.columns]]
            st.line_chart(memory_chart, color=[SPEED_COLORS[c] for c in memory_chart.columns], x_label="Разделов", y_label="МиБ")
            st.caption("Пик RSS: сумма по процессам. Два процесса обрабатывают быстрее, но занимают больше памяти.")

        max_volume = int(bench["volume_pages"].max())
        final_bench = bench[bench["volume_pages"] == max_volume].copy()
        show_columns = [c for c in ["method", "workers", "seconds", "peak_rss_mib", "peak_ram_mb",
                                   "pages_per_sec", "rows", "pages_with_prices", "errors", "empty_pages"]
                        if c in final_bench.columns]
        st.write(f"**На {max_volume} разделах**")
        bench_view = final_bench[show_columns].copy()
        if "method" in bench_view.columns:
            bench_view["method"] = bench_view["method"].map(METHOD_LABEL).fillna(bench_view["method"])
        bench_view = bench_view.rename(columns={
            "method": "Парсер",
            "workers": "Процессов",
            "seconds": "Время, с",
            "peak_rss_mib": "Пик памяти, МиБ",
            "peak_ram_mb": "Пик памяти, МиБ",
            "pages_per_sec": "Разделов/с",
            "rows": "Строк",
            "pages_with_prices": "Разделов с ценой",
            "errors": "Ошибок",
            "empty_pages": "Пустых разделов",
        })
        st.dataframe(bench_view, width="stretch", hide_index=True)

        if all(c in final_bench.columns for c in ("seconds", "pages_with_prices", "errors", "empty_pages")):
            a1 = final_bench[(final_bench["method"].astype(str) == "regex") & (final_bench["workers"] == 1)]
            a2 = final_bench[(final_bench["method"].astype(str) == "regex") & (final_bench["workers"] == 2)]
            b1 = final_bench[(final_bench["method"].astype(str) == "html") & (final_bench["workers"] == 1)]
            b2 = final_bench[(final_bench["method"].astype(str) == "html") & (final_bench["workers"] == 2)]
            if not a1.empty and not b1.empty and not a2.empty and not b2.empty:
                speed_a = a1.iloc[0]["seconds"] / a2.iloc[0]["seconds"]
                speed_b = b1.iloc[0]["seconds"] / b2.iloc[0]["seconds"]
                rows_a = int(a1.iloc[0]["rows"]) if "rows" in final_bench.columns else "—"
                rows_b = int(b1.iloc[0]["rows"]) if "rows" in final_bench.columns else "—"
                summary = (
                    f"На {max_volume} разделах A быстрее: {a1.iloc[0]['seconds']:.1f} против {b1.iloc[0]['seconds']:.1f} с "
                    f"в одном процессе и {a2.iloc[0]['seconds']:.1f} против {b2.iloc[0]['seconds']:.1f} с в двух. "
                    f"Второй процесс ускоряет A в {speed_a:.2f} раза, B — в {speed_b:.2f}. "
                    f"A выдал {rows_a} строк, B — {rows_b}. "
                    f"Цену удалось извлечь на {int(a1.iloc[0]['pages_with_prices'])} разделах A и "
                    f"{int(b1.iloc[0]['pages_with_prices'])} разделах B. "
                    f"У B: ошибок — {int(b1.iloc[0]['errors'])}, пустых разделов — {int(b1.iloc[0]['empty_pages'])}."
                )
                if "peak_rss_mib" in final_bench.columns:
                    summary += (
                        f" Пик памяти: A — {a1.iloc[0]['peak_rss_mib']:.0f} → {a2.iloc[0]['peak_rss_mib']:.0f} МиБ, "
                        f"B — {b1.iloc[0]['peak_rss_mib']:.0f} → {b2.iloc[0]['peak_rss_mib']:.0f} МиБ."
                    )
                st.markdown(summary)

        if not restarts.empty and "identical" in restarts.columns:
            st.write("**Остановка и возобновление**")
            restart_columns = [c for c in ["method", "volume_pages", "mode", "losses", "extra_rows",
                                            "duplicate_keys", "added_duplicate_keys", "identical", "rows"]
                               if c in restarts.columns]
            restart_view = restarts[restart_columns].copy()
            if "method" in restart_view.columns:
                restart_view["method"] = restart_view["method"].map(METHOD_LABEL).fillna(restart_view["method"])
            if "mode" in restart_view.columns:
                restart_view["mode"] = restart_view["mode"].map({
                    "sequential_vs_parallel": "1 против 2 процессов",
                    "sigkill": "SIGKILL и продолжение",
                    "missing_file": "Пропал HTML",
                }).fillna(restart_view["mode"])
            if "identical" in restart_view.columns:
                restart_view["identical"] = restart_view["identical"].map({True: "да", False: "нет"}).fillna(restart_view["identical"])
            restart_view = restart_view.rename(columns={
                "method": "Парсер", "volume_pages": "Разделов", "mode": "Проверка",
                "losses": "Потери", "extra_rows": "Лишние строки", "duplicate_keys": "Повторы",
                "added_duplicate_keys": "Новые повторы", "identical": "Совпало", "rows": "Строк",
            })
            st.dataframe(restart_view, width="stretch", hide_index=True)
            st.caption(
                f"Все проверки совпали: {bool(restarts['identical'].all())}; "
                f"потерь: {int(restarts['losses'].sum()) if 'losses' in restarts.columns else '—'}. "
                "Смысл: остановить обработку и продолжить с сохранённого места — результат должен совпасть с непрерывным запуском."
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
    st.dataframe(pd.DataFrame(requirements, columns=["Что проверяем", "Результат"]), width="stretch", hide_index=True)
    st.caption(
        f"Эталон — ручная разметка, с которой сравниваются парсеры; сверка 25% — сколько эталонных строк независимо проверили два участника; "
        f"Big Data — нагрузочный прогон на {max_bench_volume or '—'} разделах с повторами."
    )
    st.caption(f"Источник: {shown}; метрики — metrics_summary.csv / metrics_by_site.csv, ошибки — errors_catalog.csv.")

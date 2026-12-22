"""Price Parcel • Reproducible pilot. No demo fallbacks."""

import json
from pathlib import Path
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Price Parcel · Сравнение", layout="wide")
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
confirmed = (DATA / "confirmed/evaluation_manifest.json").exists()
folder = DATA / ("confirmed" if confirmed else "preview")


def table(p):
    return pd.read_csv(p, keep_default_na=False, encoding="utf-8-sig")


def show(df):
    st.dataframe(df, width="stretch", hide_index=True)


def ratio(a, b):
    return a / b if b else 0


info = json.loads((folder / "evaluation_manifest.json").read_text(encoding="utf-8"))
metrics = table(folder / "metrics_by_site.csv")
errors = table(folder / "errors_catalog.csv")
sources = table(DATA / "sources.csv")
checks = table(DATA / "restart_checks.csv")
speed = table(DATA / "benchmarks.csv")
st.caption("PRICE PARCEL     /     ПРАКТИКА ИТМО     /     КОНТРАКТ 1.0")
st.title("Извлечение цен на ремонт смартфонов и планшетов")
if not confirmed:
    st.warning(
        "Предварительное сравнение по черновику ИИ. Загрузка и перезапуски измерены. Ручная проверка разметки ещё не завершена."
    )
else:
    st.success("Расчёт по подтверждённым командой CSV после независимой сверки.")
st.caption(
    "A — поиск цен и соседнего текста. B — разбор заголовков, столбцов и блоков. Результаты сопоставляются один к одному."
)
tabs = st.tabs(
    ["Сравнение", "Поля и сайты", "Архив", "Ошибки", "Перезапуск и скорость", "Разметка"]
)
with tabs[0]:
    split = st.radio("Выборка", ["Общая", "train", "holdout"], horizontal=True)
    view = metrics if split == "Общая" else metrics[metrics.split == split]
    a, b, c, d = st.columns(4)
    a.metric("Сайтов", view.site_id.nunique())
    b.metric("Предложений", int(view[view.method == "A"].gold_count.sum()))
    for col, m in zip([c, d], "AB"):
        z = view[view.method == m]
        col.metric(f"Все поля верны · {m}", f"{z.exact_count.sum()} / {z.gold_count.sum()}")
    totals = []
    for m in "AB":
        z = view[view.method == m]
        g, p = z.gold_count.sum(), z.pred_count.sum()
        for title, count in [("Предложение", "tp"), ("Вся строка", "exact_count")]:
            k = z[count].sum()
            totals.append(
                {
                    "Метод": m,
                    "Критерий": title,
                    "Совпало": k,
                    "Извлечено": p,
                    "В разметке": g,
                    "Precision, %": round(100 * ratio(k, p), 2),
                    "Recall, %": round(100 * ratio(k, g), 2),
                }
            )
    show(pd.DataFrame(totals))
    chart = pd.DataFrame(totals)
    chart.index = chart["Метод"] + " · " + chart["Критерий"]
    st.bar_chart(chart[["Precision, %", "Recall, %"]], stack=False, color=["#0e7268", "#da803b"])
    st.caption(
        "Предложение найдено при совпадении позиции и сходстве названий от 0,6. Вся строка требует точного совпадения семи нормализованных полей."
    )
with tabs[1]:
    st.subheader("Точность и полнота по полям")
    f = table(folder / "metrics_fields.csv")
    v = st.selectbox("Часть архива", ["train", "holdout"])
    average = st.radio("Усреднение", ["По строкам", "По сайтам"], horizontal=True)
    f = f[f.split == v]
    prefix = "" if average == "По строкам" else "macro_"
    chart = f.pivot(index="field", columns="method", values=prefix + "recall")
    st.bar_chart(chart * 100, stack=False, color=["#0e7268", "#da803b"], y_label="Recall, %")
    show(
        f[
            [
                "field",
                "method",
                "correct",
                "pred_count",
                "gold_count",
                prefix + "precision",
                prefix + "recall",
            ]
        ]
    )
    st.caption(
        "Равные пустые значения также считаются совпадением. Верхняя граница часто пуста у обоих методов."
    )
    show(
        metrics[metrics.split == v][
            [
                "method",
                "site_id",
                "gold_count",
                "pred_count",
                "precision",
                "recall",
                "exact_row_precision",
                "exact_row_recall",
                "site_success",
            ]
        ]
    )
    show(
        table(folder / "metrics_summary.csv")[
            ["method", "split", "parsed_sites_share", "macro_precision", "macro_recall"]
        ]
    )
with tabs[2]:
    st.info(
        "В плане 14 + 6 сайтов. У electronik_spb произошёл тайм-аут. В контрольной части остались пять доступных сайтов. Независимость владельцев ещё проверяется."
    )
    show(table(DATA / "archive_stats.csv"))
    show(
        sources[
            [
                "site_id",
                "split",
                "url",
                "section_name",
                "collected_at",
                "archive_path",
                "status",
                "error",
            ]
        ]
    )
with tabs[3]:
    st.subheader("Расхождения с разметкой")
    st.caption(
        "Один спорный случай может давать пропуск и лишнюю строку. Диагноз по черновику требует проверки."
    )
    e = st.multiselect("Показать методы", ["A", "B"], default=["A", "B"])
    show(
        errors[errors.method.isin(e)][
            [
                "error_id",
                "site_id",
                "row_order",
                "raw_text",
                "error_type",
                "root_cause",
                "import_impact",
                "gold_answer",
                "method_answer",
            ]
        ]
    )
    st.write("Проверить вручную перед импортом")
    show(table(folder / "warnings.csv"))
    st.caption(
        "Не публикуйте автоматически расхождения в сумме, типе или условии. Для диапазонов проверяйте границы, для бесплатных услуг — условия."
    )
with tabs[4]:
    st.subheader("Сравнение непрерывного запуска и восстановления")
    ok = checks.identical.all() and not checks.duplicates.sum() and not checks.losses.sum()
    (st.success if ok else st.error)(
        f"Проверок {len(checks)} · потерь {checks.losses.sum()} · лишних строк {checks.duplicates.sum()}"
    )
    show(checks)
    st.bar_chart(
        speed.pivot(index="volume_pages", columns="mode", values="pages_per_sec"),
        stack=False,
        color=["#0e7268", "#da803b"],
        y_label="Страниц в секунду",
    )
    show(speed)
    st.caption(
        "Один прогон на объём и режим. Суммарная RSS родителя и потомков измерялась каждые 25 мс. Это пилот, не нагрузочный тест на сотнях страниц."
    )
with tabs[5]:
    st.write("Покрытие разделов")
    if not confirmed:
        st.info(
            "Откройте review/review.html локально. Полные проверенные разделы передайте в review/inbox/."
        )
    ref = table(folder / "gold_standard.csv" if confirmed else ROOT / "review/draft.csv")
    show(
        ref.groupby(["labeled_by", "site_id", "split", "section_name"])
        .size()
        .reset_index(name="Предложений")
    )
    show(ref)

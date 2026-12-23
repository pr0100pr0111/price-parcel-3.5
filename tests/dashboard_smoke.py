"""Проверка дашборда: без финальных данных, PROVISIONAL, HISTORICAL и FINAL.

Синтетика пишется только во временные каталоги, исследовательские CSV не трогаем.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from streamlit.testing.v1 import AppTest

root = Path(__file__).resolve().parents[1]
app = str(root / "dashboard" / "app.py")


def run(folder):
    old = os.environ.get("PP_DATA_DIR")
    os.environ["PP_DATA_DIR"] = str(folder)
    try:
        at = AppTest.from_file(app, default_timeout=60).run()
        assert not at.exception, [e.message for e in at.exception]
        return at
    finally:
        if old is None:
            os.environ.pop("PP_DATA_DIR", None)
        else:
            os.environ["PP_DATA_DIR"] = old


def write(path, text):
    path.write_text(text, encoding="utf-8")


def make(folder, final=False, historical=False):
    folder.mkdir(parents=True, exist_ok=True)
    write(folder / "gold_standard.csv",
          "site_id,split,url,section_name,row_order,service_name,price_type,amount,amount_max,currency,unit,condition,raw_text,labeled_by,annotation_status\n"
          "s,train,https://e.test,Ремонт,1,Диагностика,free,0,,RUB,услуга,,Диагностика бесплатно,test,confirmed\n")
    write(folder / "metrics_summary.csv",
          "method,split,sites,precision,recall,exact_row_acc,name_acc,type_acc,amount_acc,amount_max_acc,currency_acc,unit_acc,cond_acc\n"
          "A,train,1,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0\n"
          "B,holdout,1,0.5,0.5,0.0,0.5,0.5,0.5,0.5,0.5,0.5,0.5\n")
    write(folder / "metrics_by_site.csv",
          "method,site_id,split,tp,gold_count,pred_count,precision,recall,exact_row_acc,site_success\n"
          "A,s,train,1,1,1,1.0,1.0,1.0,True\n")
    write(folder / "errors_catalog.csv",
          "error_id,site_id,url,row_order,method,error_type,raw_text,review_status\n"
          "A-1,s,https://e.test,1,A,condition,Диагностика,reviewed\n"
          "A-2,s,https://e.test,2,A,price,Замена,source_analyzed\n")
    name = "eval-v3" if historical else "experiment"
    manifest = {"final_evaluation": final, "methods": ["A", "B"], "gold_rows": 1,
                "gold_sha256": "0", "strict_contract": final}
    write(folder / "evaluation_manifest.json", json.dumps(manifest, ensure_ascii=False))
    write(folder / "benchmarks.csv",
          "method,volume_pages,seconds,peak_ram_mb,pages_per_sec\nA,10,1.0,50,10\nB,10,1.1,45,9\n")
    write(folder / "restart_checks.csv",
          "method,volume_pages,losses,duplicates,identical\nA,10,0,0,True\nB,10,0,0,True\n")
    if not final and not historical:
        write(folder / "PROVISIONAL.txt", "PROVISIONAL\n")
    return folder


def texts(at, attr):
    return " ".join(getattr(x, "value", "") for x in getattr(at, attr))


# 1. каталога финального расчёта нет -> не готово, без падений
with tempfile.TemporaryDirectory() as tmp:
    at = run(Path(tmp) / "empty")
    assert "не готово" in texts(at, "info").lower()

# 2. PROVISIONAL: метрики, ошибки, manifest и оба метода в benchmarks/restart
with tempfile.TemporaryDirectory() as tmp:
    folder = make(Path(tmp) / "provisional")
    at = run(folder)
    assert "PROVISIONAL" in texts(at, "warning")
    assert "Точность по полям" in texts(at, "markdown")
    assert len(at.dataframe) >= 5
    assert any("method" in list(df.value.columns) for df in at.dataframe)

# 3. HISTORICAL: старый eval-v3 явно помечен
with tempfile.TemporaryDirectory() as tmp:
    folder = make(Path(tmp) / "eval-v3", historical=True)
    at = run(folder)
    assert "HISTORICAL" in texts(at, "warning")

# 4. FINAL: только явный final_evaluation=true даёт финальный статус
with tempfile.TemporaryDirectory() as tmp:
    folder = make(Path(tmp) / "final", final=True)
    at = run(folder)
    assert "финальный расчёт" in texts(at, "success")
    assert "технически разобрано: 1, отдельно проверено: 1" in texts(at, "caption")
    assert "Holdout не используется" not in str(at)

print("Dashboard: empty, provisional, historical and final scenarios passed.")

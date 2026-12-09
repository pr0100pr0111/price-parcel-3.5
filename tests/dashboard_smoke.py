"""Run separately after installing requirements; synthetic data are removed."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from streamlit.testing.v1 import AppTest
from priceparcel.evaluation import evaluate, write_csv

root=Path(__file__).resolve().parents[1]
app=AppTest.from_file(str(root/'dashboard/app.py'),default_timeout=60).run()
assert not app.exception, [e.message for e in app.exception]
app.sidebar.checkbox[0].check().run()
assert not app.exception, [e.message for e in app.exception]
# Isolated temporary data directory, no research files overwritten.
import tempfile
with tempfile.TemporaryDirectory() as tmp:
    folder=Path(tmp)
    g=dict(site_id='synthetic',split='holdout',url='https://example.org/price',section_name='Телефоны',
        row_order='1',service_name='Диагностика',price_type='free',amount='0',amount_max='',currency='RUB',
        unit='услуга',condition='',raw_text='Диагностика бесплатно',labeled_by='synthetic_test')
    metrics,_,errors,_=evaluate([g],[g],'synthetic')
    write_csv(folder/'metrics_by_site.csv',metrics,list(metrics[0]))
    code=(root/'dashboard/app.py').read_text().replace('data_folder_path = project_root_folder_path / "data"',f'data_folder_path = Path({str(folder)!r})')
    app=AppTest.from_string(code,default_timeout=60).run()
    assert not app.exception,[e.message for e in app.exception]
    assert any('micro' in m.value for m in app.markdown)
print('Dashboard: empty, demo, synthetic metrics/micro scenarios passed.')

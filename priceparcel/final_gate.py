"""Check the evidence needed before running final quality metrics."""
import json
from pathlib import Path
from .contract import check_contract
from .quality import gold_readiness
from .review_completion import check_review_completion


def final_gate(gold, dataset, review_folder, review_source):
    rows = check_contract(gold, 'gold')
    readiness = gold_readiness(rows, json.loads(Path(dataset).read_text(encoding='utf-8')))
    if not readiness['ready']:
        raise ValueError('Эталон не готов к итоговой оценке: ' + '; '.join(readiness['problems']))
    review = check_review_completion(review_folder, review_source, gold)
    return {'gold_readiness': readiness, 'independent_review': review,
            'note': 'Это допуск к расчёту качества, не подтверждение завершения Big Data, полноты разделов или независимости holdout.'}

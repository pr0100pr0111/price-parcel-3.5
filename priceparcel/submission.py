"""Read-only final handover checks; no merging, cleanup, approvals or generated metrics."""
import hashlib
import json
from pathlib import Path
from .final_gate import final_gate
from .handover import inspect_handover


def verify_submission(root, specification):
    root=Path(root).resolve()
    issues=[];files={};hashes={}
    for role,relative in specification['files'].items():
        path=(root/relative).resolve()
        if root not in path.parents:
            issues.append(f'outside_submission:{role}')
            continue
        files[role]=path
        if not path.is_file() or not path.stat().st_size:
            issues.append(f'missing_or_empty:{role}')
        else:
            hashes[role]=hashlib.sha256(path.read_bytes()).hexdigest()
    proof={}
    # Report data readiness even when final report files have not yet been created.
    if issues and all(role in hashes for role in ('gold', 'dataset')):
        try:
            from .contract import check_contract
            from .quality import gold_readiness
            readiness = gold_readiness(check_contract(files['gold'], 'gold'),
                                       json.loads(files['dataset'].read_text(encoding='utf-8')))
            issues.extend('gold_readiness:' + problem for problem in readiness['problems'])
        except (ValueError, KeyError, OSError) as error:
            issues.append('gold_readiness:' + str(error))
    if not issues:
        try:
            proof=final_gate(files['gold'], files['dataset'], files['review_manifest'].parent,
                             files['review_source'], files.get('review_base_gold'),
                             files.get('review_exclusions'))
            predictions={'regex':files['prediction_a'],'html':files['prediction_b']}
            preflight=inspect_handover(files['gold'],files['sources'],files['dataset'],predictions,sections_path=files['sections'])
            if not preflight['technical_ready']:
                issues.extend('handover:'+item for item in preflight['technical_issues'])
            manifest=json.loads(files['evaluation_manifest'].read_text(encoding='utf-8'))
            if not manifest.get('final_evaluation') or not manifest.get('strict_contract'):
                issues.append('evaluation_not_final')
            if manifest.get('gold_sha256')!=hashes['gold']:
                issues.append('evaluation_gold_changed')
            for method,role in [('regex','prediction_a'),('html','prediction_b')]:
                if manifest.get('predictions',{}).get(method)!=hashes[role]:
                    issues.append('evaluation_prediction_changed:'+method)
            evidence=manifest.get('final_evidence',{}).get('independent_review',{})
            if evidence.get('evidence_sha256')!=proof['independent_review']['evidence_sha256']:
                issues.append('review_documents_changed_after_evaluation')
            if files.get('review_base_gold'):
                for name in ('base_gold_sha256', 'exclusions_sha256', 'final_gold_sha256'):
                    if evidence.get(name) != proof['independent_review'].get(name):
                        issues.append('review_projection_changed_after_evaluation:'+name)
        except (ValueError,KeyError,OSError) as error:
            issues.append('final_evidence:'+str(error))
    return dict(automated_checks_passed=not issues,issues=issues,file_sha256=hashes,
                required_manual_checks=['Big Data: реальные объёмы, одинаковое окружение, память всех процессов, объяснение замеров',
                    'Минимум 15 актуальных ошибок: достоверные причины и последствия',
                    'Доказательства владельцев и история использования holdout',
                    'Чистая установка всего проекта, дашборд, содержательный отчёт и готовые слайды',
                    'Открытый PR в main, biqiboqi с write и назначением ревьюером'],
                note='Pass is not approval of scientific conclusions or human participation. Nothing deleted or changed.')

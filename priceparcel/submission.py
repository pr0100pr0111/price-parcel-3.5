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
            recorded_inputs = manifest.get('final_evidence', {}).get('handover', {}).get('inputs', {})
            for role in ('gold', 'dataset', 'sources', 'sections'):
                if recorded_inputs.get(role, {}).get('sha256') != hashes.get(role):
                    issues.append('evaluation_input_changed:' + role)
            if files.get('parser_sources'):
                from .handover import check_section_boundaries
                check_section_boundaries(files['parser_sources'], files['sections'])
                if manifest.get('final_evidence', {}).get('parser_sources_sha256') != hashes['parser_sources']:
                    issues.append('evaluation_input_changed:parser_sources')
            for method,role in [('regex','prediction_a'),('html','prediction_b')]:
                if manifest.get('predictions',{}).get(method)!=hashes[role]:
                    issues.append('evaluation_prediction_changed:'+method)
            artifacts = manifest.get('artifact_sha256', {})
            for name, role in [('metrics_by_site.csv', 'metrics_by_site'),
                               ('metrics_summary.csv', 'metrics_summary'),
                               ('errors_catalog.csv', 'errors_catalog')]:
                if artifacts and artifacts.get(name) != hashes[role]:
                    issues.append('evaluation_artifact_changed:' + role)
            if files.get('error_analysis'):
                analysis = manifest.get('error_analysis', {})
                if analysis.get('analyses_sha256') != hashes['error_analysis']:
                    issues.append('error_analysis_not_bound_to_evaluation')
                if analysis.get('analyzed_records', 0) < 15:
                    issues.append('insufficient_analyzed_errors')
            evidence=manifest.get('final_evidence',{}).get('independent_review',{})
            if evidence.get('evidence_sha256')!=proof['independent_review']['evidence_sha256']:
                issues.append('review_documents_changed_after_evaluation')
            if files.get('review_base_gold'):
                for name in ('base_gold_sha256', 'exclusions_sha256', 'final_gold_sha256'):
                    if evidence.get(name) != proof['independent_review'].get(name):
                        issues.append('review_projection_changed_after_evaluation:'+name)
            if files.get('owner_acceptance'):
                decision = json.loads(files['dataset'].read_text(encoding='utf-8')).get('owner_assessment', {})
                receipt = json.loads(files['owner_acceptance'].read_text(encoding='utf-8'))
                if (decision.get('decision') != receipt.get('decision') or
                        decision.get('reviewed_by') != receipt.get('accepted_by') or
                        decision.get('statement') != receipt.get('statement') or
                        set(decision.get('accepted_sites', [])) != set(receipt.get('accepted_sites', []))):
                    issues.append('owner_acceptance_receipt_mismatch')
            if files.get('archive') and files.get('archive_verification'):
                archive_receipt = json.loads(files['archive_verification'].read_text(encoding='utf-8'))
                if hashes['archive'] != archive_receipt.get('corrected_zip_sha256'):
                    issues.append('archive_hash_mismatch')
        except (ValueError,KeyError,OSError) as error:
            issues.append('final_evidence:'+str(error))
    return dict(automated_checks_passed=not issues,issues=issues,file_sha256=hashes,
                required_manual_checks=['Big Data: реальные объёмы, одинаковое окружение, память всех процессов, объяснение замеров',
                    'Минимум 15 актуальных ошибок: достоверные причины и последствия',
                    'Доказательства владельцев и история использования holdout',
                    'Чистая установка всего проекта, дашборд, содержательный отчёт и готовые слайды',
                    'Открытый PR в main, biqiboqi с write и назначением ревьюером'],
                note='Pass is not approval of scientific conclusions or human participation. Nothing deleted or changed.')

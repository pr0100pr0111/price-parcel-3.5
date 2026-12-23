"""Readiness checks for the agreed minimum and source split."""
from collections import Counter
from .evaluation import check_gold


def gold_readiness(rows, dataset):
    check_gold(rows)
    sites = {s['site_id']: s for s in dataset['sites']}
    problems = []
    covered = set()
    pages = set()
    confirmed_rows = []
    for row in rows:
        sid = row['site_id']
        if sid not in sites or row['split'] != sites[sid]['split']:
            problems.append(f'Источник или split не совпадает с конфигом: {sid}')
        elif row.get('annotation_status') == 'confirmed' and row.get('labeled_by') in {'u01','u02','u03','u04','u05'}:
            confirmed_rows.append(row)
            covered.add(sid)
            pages.add(row['url'].split('#')[0])
    splits = Counter(row['split'] for row in confirmed_rows)
    if len(confirmed_rows) < 120:
        problems.append('Нужно минимум 120 подтверждённых предложений')
    if len(pages) < 20:
        problems.append('Нужно минимум 20 разных страниц с подтверждёнными предложениями')
    if len(covered) < 12:
        problems.append('Нужно минимум 12 сайтов с подтверждёнными предложениями')
    if not splits['train'] or not splits['holdout']:
        problems.append('Нужны подтверждённые предложения train и holdout')
    owner_groups = {}
    for site in sites.values():
        group = site.get('owner_group')
        if group and group in owner_groups and owner_groups[group] != site['split']:
            problems.append(f'Одна группа владельца в двух выборках: {group}')
        if group:
            owner_groups[group] = site['split']
    unverified = sorted(sid for sid in covered if sites[sid].get('ownership_verified') is not True)
    decision = dataset.get('owner_assessment', {})
    accepted = set()
    if (decision.get('decision') == 'accept_incomplete_evidence'
            and decision.get('reviewed_by') == 'u01'
            and isinstance(decision.get('statement'), str)
            and decision['statement'].strip()
            and isinstance(decision.get('accepted_sites'), list)):
        accepted = {sid for sid in decision['accepted_sites'] if isinstance(sid, str)}
    accepted_unverified = sorted(sid for sid in unverified if sid in accepted
                                 and sites[sid].get('owner_review_status') == 'coordinator_accepted_uncertain')
    pending = sorted(set(unverified) - set(accepted_unverified))
    if pending:
        problems.append('Не подтверждены владельцы размеченных сайтов: '+', '.join(pending))
    unconfirmed = len(rows)-len(confirmed_rows)
    if unconfirmed:
        problems.append('Все строки итогового эталона должны быть подтверждены человеком')
    verified_groups = {sites[sid].get('owner_group') for sid in covered if sites[sid].get('ownership_verified') is True and sites[sid].get('owner_group')}
    if any(not sites[sid].get('owner_group') for sid in covered):
        problems.append('Для размеченных сайтов нужны подтверждённые группы владельцев')
    return dict(unconfirmed_rows=unconfirmed, verified_owner_groups=len(verified_groups), total_rows=len(rows), confirmed_rows=len(confirmed_rows), confirmed_pages=len(pages),
                confirmed_sites=len(covered), confirmed_by_split=dict(splits),
                confirmed_by_labeler=dict(Counter(r['labeled_by'] for r in confirmed_rows)),
                owner_checks_pending=pending, owner_identity_unverified=unverified,
                coordinator_accepted_unverified=accepted_unverified,
                owner_assessment=decision if accepted_unverified else {},
                ready=not problems, problems=list(dict.fromkeys(problems)))

"""Compare saved parser runs as multisets, independent of CSV row order."""
from collections import Counter
from .evaluation import FIELDS, identity, number, text


def signature(row):
    values = tuple(number(row.get(f)) if f in {'amount','amount_max'} else text(row.get(f)) for f in FIELDS)
    return (*identity(row), row['split'], *values, ' '.join((row.get('raw_text') or '').split()))


def compare_runs(baseline, resumed):
    before = Counter(signature(r) for r in baseline)
    after = Counter(signature(r) for r in resumed)
    missing = before - after
    extra = after - before
    # Count distinct offers with changed fields separately from missing/extra records.
    def by_identity(counter):
        grouped = Counter()
        for key, n in counter.items():
            grouped[key[:5]] += n
        return grouped
    changed = sum((by_identity(missing) & by_identity(extra)).values())
    duplicates_before = sum(n-1 for n in by_identity(before).values() if n > 1)
    duplicates_after = sum(n-1 for n in by_identity(after).values() if n > 1)
    return dict(baseline_rows=len(baseline), resumed_rows=len(resumed),
                missing_rows=sum(missing.values()), extra_rows=sum(extra.values()), changed_rows=changed,
                lost_rows=sum(missing.values())-changed, added_rows=sum(extra.values())-changed,
                duplicates_baseline=duplicates_before, duplicates_resumed=duplicates_after,
                identical_content=before == after,
                nonempty_baseline=bool(baseline),
                passed=bool(baseline) and before == after and duplicates_before==duplicates_after==0,
                differences=[dict(kind=kind,record=list(map(str,k)),count=v) for kind,c in [('missing',missing),('extra',extra)] for k,v in c.items()])

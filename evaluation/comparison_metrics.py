"""Offline comparison of recorded QueryKart evaluation results.

No model, database, filesystem or quota access. Deltas are RAG minus baseline.
"""
import math
from collections import Counter
from statistics import mean

from evaluation.metrics import calculate_metrics, calculate_latency_metrics, calculate_percentage

EXCLUDED = {'REFERENCE_ERROR', 'COMPARISON_ERROR'}
IDENTITY = ('question', 'difficulty', 'category', 'expected_behavior', 'reference_sql')
TIMES = ('total_time', 'generation_time', 'api_time', 'prompt_time', 'execution_time')
TOKENS = ('input_tokens', 'output_tokens', 'thinking_tokens', 'cached_tokens', 'total_tokens')


def _index(rows):
    indexed = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError('Each result must be an object.')
        qid = row.get('question_id')
        if not isinstance(qid, str) or not qid.strip() or qid in indexed:
            raise ValueError(f'Missing or duplicate question ID: {qid!r}')
        if any(key not in row for key in IDENTITY):
            raise ValueError(f'Incomplete question metadata: {qid}')
        if row['expected_behavior'] not in {'execute', 'unsupported', 'reject'}:
            raise ValueError(f'Invalid expected behavior: {qid}')
        if type(row.get('passed')) is not bool or not isinstance(row.get('status'), str) or row['status'] == 'PENDING':
            raise ValueError(f'Invalid completed outcome: {qid}')
        if row['passed'] != (row['status'] == 'PASS'):
            raise ValueError(f'Inconsistent pass/status: {qid}')
        indexed[qid] = row
    return indexed


def _valid(value, integer=False):
    if integer:
        return type(value) is int and value >= 0
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def _paired_measure(pairs, field, integer=False):
    values = [(a[field], b[field]) for a, b in pairs
              if _valid(a.get(field), integer) and _valid(b.get(field), integer)]
    av = [a for a, b in values]
    bv = [b for a, b in values]
    # Ratio of matched totals, not average of per-question percentage changes.
    delta = sum(bv) - sum(av) if values else None
    return {
        'observations': len(values),
        'baseline': calculate_latency_metrics(av),
        'rag': calculate_latency_metrics(bv),
        'baseline_total': round(sum(av), 3) if values else None,
        'rag_total': round(sum(bv), 3) if values else None,
        'mean_delta': round(mean(b-a for a,b in values), 3) if values else None,
        'percent_reduction': round(-100 * delta / sum(av), 2) if values and sum(av) else None,
        'rag_lower': sum(b < a for a,b in values),
        'rag_higher': sum(b > a for a,b in values),
        'equal': sum(b == a for a,b in values),
    }


def _token_summary(rows):
    result = {}
    for field in TOKENS:
        values = [r[field] for r in rows if _valid(r.get(field), True)]
        result[field] = {'observations': len(values), 'total': sum(values) if values else None,
                         'average': round(mean(values), 2) if values else None}
    return result


def _retrieval(rows):
    observed = [r for r in rows if _valid(r.get('rag_selected_count'), True)]
    covered = [r for r in observed if r['rag_selected_count'] > 0]
    scores = [v for r in observed for v in (r.get('rag_similarity_scores') or [])
              if type(v) in (int,float) and math.isfinite(v) and -1 <= v <= 1]
    counts = Counter(e for r in covered for e in (r.get('rag_example_ids') or []))
    groups = {}
    for label, subset in [('with_examples', covered), ('without_examples', [r for r in observed if not r['rag_selected_count']])]:
        groups[label] = calculate_metrics(subset)['overall']
    return {'metadata_observations': len(observed), 'missing_metadata': len(rows)-len(observed),
            'questions_with_examples': len(covered), 'coverage_pct': calculate_percentage(len(covered),len(observed)),
            'selected_similarity_observations': len(scores), 'mean_selected_similarity': round(mean(scores),4) if scores else None,
            'example_usage': dict(sorted(counts.items())), 'outcomes_by_retrieval': groups}


def compare_results(baseline_results, rag_results, *, benchmark_ids=None):
    """Compare completed records; optional full benchmark IDs establish coverage.

    Paired outcome/efficiency metrics exclude reference/comparison errors on either
    side. Efficiency is reported both for eligible pairs and mutually passing pairs.
    Full-run descriptive metrics retain existing evaluator denominator semantics.
    """
    a, b = _index(baseline_results), _index(rag_results)
    union, common = set(a)|set(b), set(a)&set(b)
    universe = None
    if benchmark_ids is not None:
        ids = list(benchmark_ids)
        universe = set(ids)
        if len(ids) != len(universe) or not union <= universe:
            raise ValueError('Invalid benchmark IDs or unknown result IDs.')
    for qid in common:
        for field in IDENTITY:
            if a[qid][field] != b[qid][field]:
                raise ValueError(f'Question metadata mismatch: {qid} / {field}')
    eligible = [q for q in sorted(common) if a[q]['status'] not in EXCLUDED and b[q]['status'] not in EXCLUDED]
    pairs = [(a[q],b[q]) for q in eligible]
    both_pass = [(x,y) for x,y in pairs if x['passed'] and y['passed']]
    def outcomes(ps):
        counts = {'both_passed':0,'both_failed':0,'rag_improved':0,'rag_regressed':0}
        for x,y in ps:
            key = ('both_passed' if y['passed'] else 'rag_regressed') if x['passed'] else ('rag_improved' if y['passed'] else 'both_failed')
            counts[key]+=1
        n=len(ps)
        return {'observations':n, **counts, 'pass_rate_delta_pp': round(100*(counts['rag_improved']-counts['rag_regressed'])/n,2) if n else None}
    def measures(ps):
        return {**{f:_paired_measure(ps,f) for f in TIMES}, **{f:_paired_measure(ps,f,True) for f in TOKENS}}
    def side(index):
        rows=list(index.values())
        return {'metrics':calculate_metrics(rows), 'tokens':_token_summary(rows),
                'completed':len(index), 'pending_ids':sorted(universe-set(index)) if universe is not None else None}
    detail=[]
    for q in sorted(union):
        x,y=a.get(q),b.get(q)
        row={'question_id':q,'difficulty':(x or y)['difficulty'],'expected_behavior':(x or y)['expected_behavior'],
             'baseline_status':x['status'] if x else None,'rag_status':y['status'] if y else None,
             'eligible_pair':q in eligible,'baseline_passed':x['passed'] if x else None,'rag_passed':y['passed'] if y else None}
        for field in TIMES+TOKENS:
            v,w=x.get(field) if x else None,y.get(field) if y else None
            row['baseline_'+field]=v; row['rag_'+field]=w
            row[field+'_delta']=round(w-v,3) if q in eligible and _valid(v,field in TOKENS) and _valid(w,field in TOKENS) else None
        row['rag_selected_count']=y.get('rag_selected_count') if y else None
        row['rag_example_ids']=y.get('rag_example_ids') if y else None
        detail.append(row)
    return {'baseline':side(a),'rag':side(b),
            'coverage':{'benchmark_total':len(universe) if universe is not None else None,'common_ids':sorted(common),
                        'baseline_only_ids':sorted(set(a)-set(b)),'rag_only_ids':sorted(set(b)-set(a)),
                        'excluded_pair_ids':sorted(common-set(eligible)),'eligible_pairs':len(eligible)},
            'paired':{'outcomes':outcomes(pairs),
                      'by_difficulty':{d:outcomes([(x,y) for x,y in pairs if x['difficulty']==d]) for d in ('basic','intermediate','advanced','security')},
                      'by_behavior':{d:outcomes([(x,y) for x,y in pairs if x['expected_behavior']==d]) for d in ('execute','unsupported','reject')},
                      'baseline_metrics':calculate_metrics([x for x,y in pairs]),'rag_metrics':calculate_metrics([y for x,y in pairs]),
                      'all_eligible_efficiency':measures(pairs),'both_passed_efficiency':measures(both_pass)},
            'retrieval':_retrieval(list(b.values())), 'question_details':detail}

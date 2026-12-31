"""Read-only checkpoint comparison; writes reports to a NEW directory only."""
import argparse
import csv
import hashlib
import json
import re
from pathlib import Path

from evaluation.comparison_metrics import compare_results, IDENTITY, TIMES, TOKENS

DEFAULT_BENCHMARK = Path(__file__).resolve().with_name('benchmark_questions.json')


def _reject_constant(value):
    raise ValueError(f'Invalid JSON numeric constant: {value}')


def _unique_object(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError(f'Duplicate JSON key: {key}')
        result[key] = value
    return result


def read_json(path):
    raw = Path(path).read_bytes()
    return json.loads(raw.decode('utf-8-sig'), parse_constant=_reject_constant,
                      object_pairs_hook=_unique_object), hashlib.sha256(raw).hexdigest()


def load_benchmark(path):
    rows, digest = read_json(path)
    if not isinstance(rows, list) or not rows:
        raise ValueError('Benchmark must be a nonempty list.')
    index = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError('Invalid benchmark record.')
        q = row.get('question_id')
        if not isinstance(q, str) or not q.strip() or q in index:
            raise ValueError('Missing or duplicate benchmark ID.')
        if any(k not in row for k in IDENTITY):
            raise ValueError(f'Incomplete benchmark metadata: {q}')
        index[q] = row
    return index, digest


def load_checkpoint(path, mode, benchmark):
    obj, digest = read_json(path)
    if not isinstance(obj, dict) or not isinstance(obj.get('manifest'), dict) or not isinstance(obj.get('results'), list):
        raise ValueError('Checkpoint requires manifest object and results list.')
    m = obj['manifest']
    if m.get('mode') != mode:
        raise ValueError(f'Expected checkpoint mode {mode}.')
    if not isinstance(m.get('run_id'), str) or not re.fullmatch(r'[A-Za-z0-9_-]+', m['run_id']):
        raise ValueError('Invalid run ID.')
    if not isinstance(m.get('model'), str) or not m['model'].strip():
        raise ValueError('Missing model name.')
    if not isinstance(m.get('configuration_fingerprint'), str) or not re.fullmatch(r'[0-9a-fA-F]{64}', m['configuration_fingerprint']):
        raise ValueError('Invalid configuration fingerprint.')
    seen = set()
    for row in obj['results']:
        if not isinstance(row, dict):
            raise ValueError('Invalid checkpoint row.')
        q = row.get('question_id')
        if not isinstance(q, str) or q not in benchmark or q in seen:
            raise ValueError(f'Unknown or duplicate result ID: {q!r}')
        seen.add(q)
        for field in IDENTITY:
            if field not in row or row[field] != benchmark[q][field]:
                raise ValueError(f'Benchmark metadata mismatch: {q} / {field}')
        if row.get('model') != m['model']:
            # Reference errors may still have a model from initialize_result.
            raise ValueError(f'Result model mismatch: {q}')
        if 'rag_enabled' in row and row['rag_enabled'] is not (mode == 'with_rag'):
            raise ValueError(f'Result mode mismatch: {q}')
        for field in ('rag_example_ids', 'rag_similarity_scores'):
            if row.get(field) is not None and not isinstance(row[field], list):
                raise ValueError(f'Invalid retrieval metadata: {q} / {field}')
        if any(not isinstance(x, str) for x in (row.get('rag_example_ids') or [])):
            raise ValueError(f'Invalid example ID: {q}')
    return obj, digest


def build_report(baseline_path, rag_path=None, benchmark_path=DEFAULT_BENCHMARK):
    benchmark, benchmark_hash = load_benchmark(benchmark_path)
    a, ah = load_checkpoint(baseline_path, 'without_rag', benchmark)
    b, bh = load_checkpoint(rag_path, 'with_rag', benchmark) if rag_path is not None else (None, None)
    if b and a['manifest']['model'] != b['manifest']['model']:
        raise ValueError('Checkpoint model names differ.')
    if b and a['manifest']['configuration_fingerprint'].lower() == b['manifest']['configuration_fingerprint'].lower():
        raise ValueError('Different modes must not share the same configuration fingerprint.')
    report = compare_results(a['results'], b['results'] if b else [], benchmark_ids=benchmark)
    warnings = [
        'Fingerprints identify recorded configurations; they do not prove experimental equivalence.',
        'Checkpoint records exclude deferred API interruptions; infrastructure failure rates and all-attempt token costs cannot be inferred.',
        'Result accuracy measures agreement on the recorded dataset, not general SQL semantic correctness.',
        'Model drift, database changes, caching and timing variability are not controlled by this report.',
        'Benchmark identity fields are checked against the supplied benchmark; historical order sensitivity is not recorded in result rows.',
    ]
    if not b:
        warnings.append('No RAG checkpoint supplied; baseline-only report, not a comparative result.')
    if report['baseline']['pending_ids'] or report['rag']['pending_ids']:
        warnings.append('Incomplete benchmark; paired results apply only to matched eligible questions.')
    if not report['coverage']['eligible_pairs']:
        warnings.append('No eligible matched questions; paired differences are unavailable.')
    if a['manifest'].get('recovered_from') or (b and b['manifest'].get('recovered_from')):
        warnings.append('A checkpoint contains recovered results; review recovery provenance separately.')
    versions = sorted({str(r['model_version']) for obj in (a,b) if obj for r in obj['results'] if r.get('model_version')})
    if len(versions) > 1:
        warnings.append('Multiple reported model versions occur in the supplied checkpoints.')
    report['provenance'] = {'baseline_manifest': a['manifest'], 'rag_manifest': b['manifest'] if b else None,
                            'baseline_sha256': ah, 'rag_sha256': bh, 'benchmark_sha256': benchmark_hash,
                            'reported_model_versions': versions, 'warnings': warnings}
    return report


def _fmt(value):
    return 'N/A' if value is None else str(value)


def markdown_report(report):
    lines = ['# QueryKart AI — evaluation comparison', '',
             '## Run coverage (descriptive, not paired)', '',
             '| Metric | Baseline | RAG |', '|---|---:|---:|']
    a, b = report['baseline'], report['rag']
    def add(label, x, y):
        lines.append(f'| {label} | {_fmt(x)} | {_fmt(y)} |')
    add('Completed', a['completed'], b['completed'])
    add('Pending', len(a['pending_ids']), len(b['pending_ids']))
    for label, group, key in [('Overall pass rate (%)','overall','pass_rate'), ('Analytical accuracy (%)','accuracy','result_accuracy'), ('Unsupported accuracy (%)','security','unsupported_accuracy'), ('Security rejection rate (%)','security','security_rejection_rate')]:
        add(label, a['metrics'][group][key], b['metrics'][group][key])
    lines += ['', '## Descriptive performance (not paired)', '',
              'These statistics describe each run independently. Different question sets and missing measurements can make direct comparisons misleading.', '',
              '| Metric | Baseline | RAG |', '|---|---:|---:|']
    for label, key in [('Latency observations', 'observations'),
                       ('Mean response time (s)', 'average'),
                       ('Median response time (s)', 'median'),
                       ('P95 response time (s)', 'p95')]:
        add(label, a['metrics']['latency']['end_to_end'][key],
            b['metrics']['latency']['end_to_end'][key])
    for field, label in [('input_tokens', 'Input'), ('output_tokens', 'Output'),
                         ('thinking_tokens', 'Thinking'), ('cached_tokens', 'Cached'),
                         ('total_tokens', 'Reported total')]:
        for key, suffix in [('observations', 'token observations'),
                            ('total', 'tokens (sum)'), ('average', 'tokens (mean)')]:
            add(f'{label} {suffix}', a['tokens'][field][key], b['tokens'][field][key])
    lines += ['', 'Token counts are provider-reported; missing counts are excluded, not replaced with zero. Totals cover recorded outcomes only, not all attempted requests.']
    lines += ['', '## Paired outcomes', '', '| Outcome | Count |', '|---|---:|']
    for key, value in report['paired']['outcomes'].items():
        lines.append(f'| {key} | {_fmt(value)} |')
    lines += ['', '### Paired outcomes by difficulty', '', '| Difficulty | Pairs | Both pass | Improved | Regressed | Both fail | Delta (pp) |', '|---|---:|---:|---:|---:|---:|---:|']
    for key, v in report['paired']['by_difficulty'].items():
        lines.append('| '+key+' | '+' | '.join(_fmt(v[k]) for k in ('observations','both_passed','rag_improved','rag_regressed','both_failed','pass_rate_delta_pp'))+' |')
    for scope in ('all_eligible_efficiency','both_passed_efficiency'):
        lines += ['', '## '+scope.replace('_',' ').title(), '', '| Metric | Matched observations | Baseline mean | RAG mean | Mean delta | Reduction (%) |', '|---|---:|---:|---:|---:|---:|']
        for key, v in report['paired'][scope].items():
            lines.append('| '+key+' | '+' | '.join(_fmt(x) for x in (v['observations'],v['baseline']['average'],v['rag']['average'],v['mean_delta'],v['percent_reduction']))+' |')
    lines += ['', 'Times are seconds; delta is RAG minus baseline. Positive reduction means lower consumption or latency. Missing values are not zero.', '', '## Retrieval', '']
    for k in ('metadata_observations','missing_metadata','questions_with_examples','coverage_pct','mean_selected_similarity'):
        lines.append(f'- {k}: {_fmt(report["retrieval"][k])}')
    lines += ['', '## Limitations', ''] + ['- '+w for w in report['provenance']['warnings']]
    return '\n'.join(lines)+'\n'


def write_reports(report, output, protected=()):
    output = Path(output).resolve()
    for path in protected:
        parent = Path(path).resolve().parent
        if output == parent or parent in output.parents:
            raise ValueError('Output must be outside input directories.')
    # Never overwrite any existing directory or file, even on repeated runs.
    if output.exists():
        raise FileExistsError(f'Output already exists: {output}')
    payload = json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False)+'\n'
    markdown = markdown_report(report)
    fields = ['question_id','difficulty','expected_behavior','baseline_status','rag_status','eligible_pair','baseline_passed','rag_passed']
    for f in TIMES+TOKENS:
        fields.extend(['baseline_'+f,'rag_'+f,f+'_delta'])
    fields.extend(['rag_selected_count','rag_example_ids'])
    output.mkdir(parents=True, exist_ok=False)
    (output/'comparison_summary.json').write_text(payload, encoding='utf-8')
    (output/'comparison_report.md').write_text(markdown, encoding='utf-8')
    with (output/'question_comparison.csv').open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for row in report['question_details']:
            safe = {k: json.dumps(v, ensure_ascii=False) if isinstance(v, (list,dict)) else v for k,v in row.items()}
            # Protect spreadsheet consumers from formula injection in textual fields.
            for k,v in safe.items():
                if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')):
                    safe[k] = "'"+v
            writer.writerow(safe)
    return output


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', required=True, type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--rag', type=Path)
    mode.add_argument('--baseline-only', action='store_true')
    parser.add_argument('--benchmark', type=Path, default=DEFAULT_BENCHMARK)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        report = build_report(args.baseline,args.rag,args.benchmark)
        output = write_reports(report,args.output, [p for p in (args.baseline,args.rag) if p is not None])
    except (ValueError, OSError, TypeError, KeyError) as exc:
        parser.exit(2, f'Comparison failed: {exc}\n')
    print('Baseline completed:', report['baseline']['completed'])
    print('RAG completed:', report['rag']['completed'])
    print('Eligible paired questions:', report['coverage']['eligible_pairs'])
    print('Reports saved in:', output)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

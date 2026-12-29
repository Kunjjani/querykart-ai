"""Explicit migration of old results; never overwrite historical runs."""
import argparse
import json
import os
import re
from datetime import datetime, timezone
from evaluation.run_evaluation import RESULTS_DIR, load_benchmark, configuration_fingerprint, save_reports


def recover_checkpoint(old_id='baseline_v2', new_id='baseline_v3'):
    if not all(re.fullmatch(r'[A-Za-z0-9_-]+', x) for x in (old_id, new_id)):
        raise ValueError('Invalid run ID.')
    source = RESULTS_DIR / old_id / 'checkpoint.json'
    target = RESULTS_DIR / new_id
    if target.exists():
        raise FileExistsError('Target already exists; preserve it and inspect its checkpoint.')
    data = json.loads(source.read_text(encoding='utf-8'))
    old = data['manifest']
    if old['model'] != os.getenv('GEMINI_MODEL') or old['mode'] != 'without_rag':
        raise ValueError('Model or evaluation mode changed; start a fresh benchmark.')
    benchmark = load_benchmark()
    lookup = {q['question_id']: q for q in benchmark}
    retained, deferred = [], []
    seen = set()
    for row in data['results']:
        qid = row['question_id']
        if qid in seen or qid not in lookup:
            raise ValueError(f'Duplicate or unknown question: {qid}')
        seen.add(qid)
        for key in ('question', 'reference_sql', 'expected_behavior', 'difficulty', 'category'):
            if row[key] != lookup[qid][key]:
                raise ValueError(f'Benchmark changed: {qid}, {key}')
        if row.get('model') != old['model']:
            raise ValueError(f'Model mismatch in {qid}')
        if row.get('status') == 'GENERATION_ERROR' and re.search(r'code=(429|500|502|503|504)\s*$', row.get('message') or ''):
            deferred.append(row)
        else:
            retained.append(row)
    manifest = {**old, 'run_id': new_id, 'configuration_fingerprint': configuration_fingerprint(),
                'created_at': datetime.now(timezone.utc).isoformat(), 'recovered_from': old_id,
                'source_fingerprint': old['configuration_fingerprint'],
                'recovery_reason': 'Local quota guard and evaluation runner repairs; infrastructure failures deferred',
                'retained_questions': len(retained), 'deferred_api_questions': [r['question_id'] for r in deferred]}
    target.mkdir(parents=True, exist_ok=False)
    save_reports(target, manifest, retained, len(benchmark))
    print('Retained results:', len(retained))
    print('Passed:', sum(r['passed'] for r in retained))
    print('Deferred:', manifest['deferred_api_questions'])
    print('Remaining questions:', len(benchmark) - len(retained))

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', default='baseline_v2')
    parser.add_argument('--target', default='baseline_v3')
    parser.add_argument('--confirm-unchanged', action='store_true', required=True,
                        help='Confirm model, prompts, data dictionary, dataset and benchmark semantics unchanged.')
    args = parser.parse_args()
    recover_checkpoint(args.source, args.target)

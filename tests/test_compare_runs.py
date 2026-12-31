import copy
import csv
import json
import tempfile
import unittest
from pathlib import Path
from evaluation.compare_runs import build_report, write_reports, read_json, main, markdown_report
from tests.test_comparison_metrics import row


class TestCompareRuns(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.bench = self.root/'benchmark.json'
        self.a = self.root/'baseline'/'checkpoint.json'
        self.b = self.root/'rag'/'checkpoint.json'
        self.a.parent.mkdir(); self.b.parent.mkdir()
        self.output = self.root/'output'
        self.rows = [row(model='mock-model'), row('B02',model='mock-model')]
        self.save(self.bench,self.rows)
        self.base = {'manifest':{'run_id':'baseline','mode':'without_rag','model':'mock-model','configuration_fingerprint':'a'*64},'results':copy.deepcopy(self.rows)}
        self.rag = {'manifest':{'run_id':'rag','mode':'with_rag','model':'mock-model','configuration_fingerprint':'b'*64},'results':[row(model='mock-model',rag_enabled=True,total_time=8,rag_selected_count=1,rag_example_ids=['RAG_E1'],rag_similarity_scores=[.7])]}
        self.save(self.a,self.base); self.save(self.b,self.rag)

    def save(self,p,obj):
        p.write_text(json.dumps(obj),encoding='utf-8')

    def report(self):
        return build_report(self.a,self.b,self.bench)

    def test_partial(self):
        r=self.report(); self.assertEqual(r['coverage']['eligible_pairs'],1)
        self.assertEqual(r['rag']['pending_ids'],['B02'])
        self.assertEqual(r['paired']['all_eligible_efficiency']['total_time']['percent_reduction'],20)

    def test_baseline_only(self):
        r=build_report(self.a,None,self.bench)
        self.assertIsNone(r['provenance']['rag_manifest'])
        self.assertEqual(r['coverage']['eligible_pairs'],0)
        self.assertIsNone(r['paired']['outcomes']['pass_rate_delta_pp'])

    def test_descriptive_baseline_only(self):
        text = markdown_report(build_report(self.a, None, self.bench))
        self.assertIn('## Descriptive performance (not paired)', text)
        self.assertIn('| Mean response time (s) | 10.0 | N/A |', text)
        self.assertIn('| Reported total tokens (sum) | 200 | N/A |', text)
        self.assertIn('| Thinking tokens (sum) | N/A | N/A |', text)
        self.assertIn('| total_time | 0 | N/A | N/A | N/A | N/A |', text)

    def test_descriptive_partial(self):
        text = markdown_report(self.report())
        self.assertIn('| Latency observations | 2 | 1 |', text)
        self.assertIn('| Reported total tokens (sum) | 200 | 100 |', text)
        self.assertIn('| total_time | 1 | 10.0 | 8.0 | -2 | 20.0 |', text)

    def test_descriptive_zero_and_missing(self):
        self.base['results'][0]['thinking_tokens'] = 0
        self.save(self.a, self.base)
        text = markdown_report(build_report(self.a, None, self.bench))
        self.assertIn('| Thinking token observations | 1 | 0 |', text)
        self.assertIn('| Thinking tokens (sum) | 0 | N/A |', text)

    def test_missing_rag(self):
        self.b.unlink()
        with self.assertRaises(FileNotFoundError): self.report()

    def test_wrong_mode(self):
        self.rag['manifest']['mode']='without_rag'; self.save(self.b,self.rag)
        with self.assertRaisesRegex(ValueError,'mode'): self.report()

    def test_wrong_model(self):
        self.rag['manifest']['model']='other'; self.rag['results'][0]['model']='other'; self.save(self.b,self.rag)
        with self.assertRaisesRegex(ValueError,'model names'): self.report()

    def test_row_model(self):
        self.rag['results'][0]['model']='other'; self.save(self.b,self.rag)
        with self.assertRaisesRegex(ValueError,'model mismatch'): self.report()

    def test_fingerprint(self):
        self.rag['manifest']['configuration_fingerprint']='bad'; self.save(self.b,self.rag)
        with self.assertRaisesRegex(ValueError,'fingerprint'): self.report()

    def test_same_fingerprint(self):
        self.rag['manifest']['configuration_fingerprint']='a'*64; self.save(self.b,self.rag)
        with self.assertRaisesRegex(ValueError,'fingerprint'): self.report()

    def test_unpaired_metadata(self):
        self.base['results'][1]['question']='changed'; self.save(self.a,self.base)
        with self.assertRaisesRegex(ValueError,'metadata mismatch'): self.report()

    def test_unknown_id(self):
        self.rag['results'][0]['question_id']='X'; self.save(self.b,self.rag)
        with self.assertRaises(ValueError): self.report()

    def test_duplicate(self):
        self.rag['results'] *= 2; self.save(self.b,self.rag)
        with self.assertRaises(ValueError): self.report()

    def test_bad_row_mode(self):
        self.rag['results'][0]['rag_enabled']=False; self.save(self.b,self.rag)
        with self.assertRaisesRegex(ValueError,'mode mismatch'): self.report()

    def test_duplicate_json_key(self):
        self.b.write_text('{"a":1,"a":2}',encoding='utf-8')
        with self.assertRaises(ValueError): read_json(self.b)

    def test_nonfinite_json(self):
        self.b.write_text('{"a":NaN}',encoding='utf-8')
        with self.assertRaises(ValueError): read_json(self.b)

    def test_exports(self):
        before=self.a.read_bytes(),self.b.read_bytes()
        write_reports(self.report(),self.output,[self.a,self.b])
        r=json.loads((self.output/'comparison_summary.json').read_text(encoding='utf-8'))
        self.assertEqual(r['coverage']['eligible_pairs'],1)
        with (self.output/'question_comparison.csv').open(encoding='utf-8-sig',newline='') as f:
            rows=list(csv.DictReader(f))
        self.assertEqual(len(rows),2); self.assertEqual(rows[0]['rag_example_ids'],'["RAG_E1"]')
        self.assertIn('Incomplete benchmark',(self.output/'comparison_report.md').read_text(encoding='utf-8'))
        self.assertEqual(before,(self.a.read_bytes(),self.b.read_bytes()))

    def test_no_overwrite(self):
        self.output.mkdir()
        with self.assertRaises(FileExistsError): write_reports(self.report(),self.output)

    def test_protected_output(self):
        with self.assertRaises(ValueError): write_reports(self.report(),self.a.parent/'new',[self.a])

    def test_empty_csv(self):
        self.base['results']=[]; self.save(self.a,self.base)
        write_reports(build_report(self.a,None,self.bench),self.output)
        with (self.output/'question_comparison.csv').open(encoding='utf-8-sig') as f:
            self.assertEqual(len(list(csv.reader(f))),1)

    def test_cli(self):
        self.assertEqual(main(['--baseline',str(self.a),'--baseline-only','--benchmark',str(self.bench),'--output',str(self.output)]),0)

if __name__=='__main__': unittest.main()

import copy
import unittest
from evaluation.comparison_metrics import compare_results


def row(q='B01', passed=True, **kwargs):
    r=dict(question_id=q, question='Example '+q, difficulty='basic', category='sales', expected_behavior='execute', reference_sql='SELECT 1', passed=passed, status='PASS' if passed else 'RESULT_MISMATCH', result_match=passed, generation_success=True, execution_attempted=True, execution_success=True, validation_passed=True, total_time=10, total_tokens=100)
    r.update(kwargs)
    return r


class TestComparisonMetrics(unittest.TestCase):
    def test_empty(self):
        r=compare_results([],[])
        self.assertIsNone(r['paired']['outcomes']['pass_rate_delta_pp'])
    def test_partial(self):
        r=compare_results([row(),row('B02')],[row()],benchmark_ids=['B01','B02','B03'])
        self.assertEqual(r['coverage']['eligible_pairs'],1)
        self.assertEqual(r['rag']['pending_ids'],['B02','B03'])
    def test_no_overlap(self):
        self.assertEqual(compare_results([row()],[row('B02')])['coverage']['eligible_pairs'],0)
    def test_duplicate(self):
        with self.assertRaises(ValueError): compare_results([row(),row()],[])
    def test_metadata_mismatch(self):
        with self.assertRaises(ValueError): compare_results([row()],[row(question='different')])
    def test_reference_mismatch(self):
        with self.assertRaises(ValueError): compare_results([row()],[row(reference_sql='SELECT 2')])
    def test_unknown_benchmark(self):
        with self.assertRaises(ValueError): compare_results([row()],[],benchmark_ids=['B02'])
    def test_pending_rejected(self):
        with self.assertRaises(ValueError): compare_results([row(passed=False,status='PENDING')],[])
    def test_pass_status_consistency(self):
        with self.assertRaises(ValueError): compare_results([row(status='RESULT_MISMATCH')],[])
    def test_outcomes(self):
        a=[row('B01'),row('B02',False),row('B03'),row('B04',False)]
        b=[row('B01'),row('B02'),row('B03',False),row('B04',False)]
        o=compare_results(a,b)['paired']['outcomes']
        self.assertEqual([o[k] for k in ('both_passed','both_failed','rag_improved','rag_regressed')],[1,1,1,1])
    def test_improvement_pp(self):
        self.assertEqual(compare_results([row(passed=False)],[row()])['paired']['outcomes']['pass_rate_delta_pp'],100)
    def test_excluded(self):
        r=compare_results([row(passed=False,status='REFERENCE_ERROR')],[row()])
        self.assertEqual(r['coverage']['excluded_pair_ids'],['B01'])
        self.assertEqual(r['paired']['outcomes']['observations'],0)
    def test_comparison_error(self):
        self.assertEqual(compare_results([row()],[row(passed=False,status='COMPARISON_ERROR')])['coverage']['eligible_pairs'],0)
    def test_matched_latency(self):
        r=compare_results([row(),row('B02',total_time=1000)],[row(total_time=8)])
        m=r['paired']['all_eligible_efficiency']['total_time']
        self.assertEqual((m['mean_delta'],m['percent_reduction']),(-2,20))
    def test_missing_tokens(self):
        r=compare_results([row()],[row(total_tokens=None)])
        self.assertIsNone(r['paired']['all_eligible_efficiency']['total_tokens']['mean_delta'])
    def test_invalid_numeric(self):
        for v in (True,-1,float('nan'),float('inf'),'10'):
            r=compare_results([row()],[row(total_time=v)])
            self.assertEqual(r['paired']['all_eligible_efficiency']['total_time']['observations'],0)
    def test_zero_denominator(self):
        r=compare_results([row(total_time=0)],[row(total_time=1)])
        self.assertIsNone(r['paired']['all_eligible_efficiency']['total_time']['percent_reduction'])
    def test_both_pass_efficiency(self):
        r=compare_results([row()],[row(passed=False)])
        self.assertEqual(r['paired']['both_passed_efficiency']['total_time']['observations'],0)
    def test_token_reduction(self):
        r=compare_results([row(total_tokens=100),row('B02',total_tokens=300)],[row(total_tokens=50),row('B02',total_tokens=300)])
        self.assertEqual(r['paired']['all_eligible_efficiency']['total_tokens']['percent_reduction'],12.5)
    def test_retrieval(self):
        r=compare_results([], [row(rag_selected_count=1,rag_example_ids=['RAG_E1'],rag_similarity_scores=[.7]),row('B02',rag_selected_count=0),row('B03')])
        self.assertEqual(r['retrieval']['coverage_pct'],50)
        self.assertEqual(r['retrieval']['missing_metadata'],1)
        self.assertEqual(r['retrieval']['example_usage'],{'RAG_E1':1})
    def test_thinking_tokens(self):
        self.assertEqual(compare_results([row(thinking_tokens=5)],[])['baseline']['tokens']['thinking_tokens']['total'],5)
    def test_security_denominator(self):
        a=row('S03',expected_behavior='reject',reference_sql=None,result_match=None)
        r=compare_results([a],[copy.deepcopy(a)])
        self.assertEqual(r['paired']['by_behavior']['reject']['both_passed'],1)
        self.assertIsNone(r['baseline']['metrics']['accuracy']['result_accuracy'])
    def test_no_mutation(self):
        a=[row()]; b=copy.deepcopy(a); before=copy.deepcopy(a)
        compare_results(a,b)
        self.assertEqual(a,before); self.assertEqual(b,before)
    def test_details(self):
        r=compare_results([row()],[row(total_time=12)])
        self.assertEqual(r['question_details'][0]['total_time_delta'],2)

if __name__ == '__main__':
    unittest.main()

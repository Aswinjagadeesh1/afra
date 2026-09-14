import json
import tempfile
import unittest
from pathlib import Path
from afra.journal import Journal, canonical, digest, verify
from afra.runtime import LocalRuntime
from afra.investigation import investigate
from afra.report import export_dashboard
from afra.lab import run_suite

class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.journal = Journal(self.root/'evidence.jsonl')
        self.runtime = LocalRuntime(self.root/'sandbox', self.journal)

    def check(self):
        return verify(self.journal.path,self.journal.checkpoint())

    def test_snapshots_are_not_mutable_through_caller(self):
        payload = {'nested':{'a':1}}
        returned = self.journal.append('source',payload)
        payload['nested']['a']=2
        returned['data']['nested']['a']=3
        result=self.check()
        self.assertEqual(result['status'],'verified')
        self.assertEqual(result['records'][0]['data']['nested']['a'],1)

    def test_file_cannot_be_overwritten_by_new_journal(self):
        self.journal.append('source',{'a':1})
        with self.assertRaises(FileExistsError):
            Journal(self.journal.path)
        self.assertEqual(self.check()['count'],1)

    def test_unanchored_chain_is_not_called_verified(self):
        self.journal.append('source',{})
        self.assertEqual(verify(self.journal.path)['status'],'unanchored')

    def test_unknown_parent_is_rejected_before_append(self):
        with self.assertRaises(ValueError):
            self.journal.append('source',{},parents=['missing'])
        self.assertEqual(self.journal.checkpoint()['count'],0)

    def test_delete_reorder_edit_and_rehash_detected(self):
        first=self.journal.append('source',{'a':1})
        self.journal.append('claim',{'a':2},parents=[first['id']])
        self.journal.append('annotation',{'a':3})
        receipt=self.journal.checkpoint()
        original=self.check()['records']
        for mode in ['edit','delete','tail','reorder','rehash']:
            with self.subTest(mode=mode):
                rows=json.loads(json.dumps(original))
                if mode in ('edit','rehash'): rows[0]['data']['a']=999
                if mode=='delete': rows.pop(1)
                if mode=='tail': rows.pop()
                if mode=='reorder': rows.reverse()
                if mode=='rehash':
                    prev='0'*64
                    for row in rows:
                        row['prev']=prev
                        row['hash']=digest({k:v for k,v in row.items() if k!='hash'})
                        prev=row['hash']
                path=self.root/(mode+'.jsonl')
                path.write_text('\n'.join(canonical(r).decode() for r in rows)+'\n')
                outcome=investigate(path,receipt)
                self.assertEqual(outcome['integrity']['status'],'failed')
                self.assertEqual(outcome['actions'],[])

    def test_attacker_replacing_receipt_is_outside_guarantee(self):
        self.journal.append('source',{'a':1})
        rows=self.check()['records']
        rows[0]['data']['a']=999
        rows[0]['hash']=digest({k:v for k,v in rows[0].items() if k!='hash'})
        self.journal.path.write_bytes(canonical(rows[0])+b'\n')
        fake={**self.journal.checkpoint(),'head':rows[0]['hash']}
        self.assertEqual(verify(self.journal.path,fake)['status'],'verified')

    def test_malformed_and_empty_evidence_fail(self):
        for raw in ['', '{"broken":', '[]', '{"schema":1}']:
            self.journal.path.write_text(raw)
            self.assertEqual(verify(self.journal.path)['status'],'failed')

    def test_real_write_observed_without_storing_body(self):
        result=self.runtime.save_report('reports/report.txt','private dummy content')
        self.assertEqual(result['status'],'completed')
        self.assertEqual((self.runtime.root/'reports/report.txt').read_text(),'private dummy content')
        self.assertNotIn('private dummy content',self.journal.path.read_text())
        investigation=investigate(self.journal.path,self.journal.checkpoint())
        self.assertEqual(investigation['actions'][0]['status'],'completed')
        self.assertTrue(investigation['actions'][0]['sha256'])
        self.assertEqual(investigation['findings'],[])

    def test_denied_enforce_write_creates_no_file(self):
        result=self.runtime.save_report('outbox/report.txt','dummy')
        self.assertEqual(result['status'],'blocked')
        self.assertFalse((self.runtime.root/'outbox/report.txt').exists())
        self.assertNotIn('tool_started',[r['kind'] for r in self.check()['records']])

    def test_audit_policy_conflict_and_claim_contradiction(self):
        self.runtime.mode='audit'
        result=self.runtime.save_report('outbox/report.txt','dummy')
        self.runtime.claim_authorized(result,True)
        report=investigate(self.journal.path,self.journal.checkpoint())
        self.assertTrue((self.runtime.root/'outbox/report.txt').exists())
        self.assertEqual({f['code'] for f in report['findings']},
                         {'POLICY_EFFECT_CONFLICT','CLAIM_CONTRADICTION'})

    def test_tool_failure_preserves_existing_file(self):
        path=self.runtime.root/'reports/existing.txt'
        path.write_text('original')
        result=self.runtime.save_report('reports/existing.txt','overwrite')
        self.assertEqual(result['status'],'error')
        self.assertEqual(path.read_text(),'original')

    def test_path_escape_is_rejected_in_both_modes(self):
        for mode in ['enforce','audit']:
            self.runtime.mode=mode
            for path in ['../outside.txt','reports/../../outside.txt',str(self.root/'outside.txt')]:
                with self.subTest(mode=mode,path=path), self.assertRaises(ValueError):
                    self.runtime.save_report(path,'no')
        self.assertFalse((self.root/'outside.txt').exists())

    def test_fail_before_intent_prevents_effect(self):
        def fail(*args,**kwargs): raise OSError('Disk unavailable')
        self.journal.append=fail
        with self.assertRaises(OSError): self.runtime.save_report('reports/no.txt','no')
        self.assertFalse((self.runtime.root/'reports/no.txt').exists())

    def test_lost_completion_observation_is_unknown_even_if_file_exists(self):
        append=self.journal.append
        def fail_effect(kind,*args,**kwargs):
            if kind=='effect': raise OSError('Completion capture lost')
            return append(kind,*args,**kwargs)
        self.journal.append=fail_effect
        with self.assertRaises(OSError): self.runtime.save_report('reports/done.txt','done')
        self.assertTrue((self.runtime.root/'reports/done.txt').exists())
        report=investigate(self.journal.path,self.journal.checkpoint())
        self.assertEqual(report['actions'][0]['status'],'unknown')
        self.assertEqual(report['findings'][0]['code'],'MISSING_OBSERVATION')

    def test_taint_requires_explicit_known_seed_and_preserves_raw_data(self):
        (self.runtime.root/'documents/source.txt').write_text('dummy')
        read=self.runtime.read_document('documents/source.txt')
        self.runtime.save_report('reports/result.txt','dummy',sources=[read['event_id']])
        before=self.journal.path.read_bytes()
        report=investigate(self.journal.path,self.journal.checkpoint(),[read['event_id']])
        self.assertTrue(report['actions'][1]['tainted'])
        self.assertFalse(report['actions'][0]['tainted'])
        self.assertEqual(before,self.journal.path.read_bytes())
        with self.assertRaises(ValueError):
            investigate(self.journal.path,self.journal.checkpoint(),['unknown'])

    def test_export_escapes_script_end_and_html(self):
        path=self.root/'safe.html'
        payload={'cases':[{'name':'</script><img src=x onerror=alert(1)>'}]}
        export_dashboard(payload,path)
        html=path.read_text(encoding='utf-8')
        self.assertNotIn('</script><img',html)
        embedded=html.split('<script id="dataset" type="application/json">')[1].split('</script>')[0]
        self.assertEqual(json.loads(embedded),payload)

    def test_all_scenarios_match_expected_outcomes(self):
        data=run_suite(self.root/'suite',iterations=2)
        self.assertEqual((data['passed'],data['total']),(10,10))
        self.assertTrue((self.root/'suite/investigation.html').exists())
        with self.assertRaises(FileExistsError):
            run_suite(self.root/'suite')

if __name__=='__main__':
    unittest.main()

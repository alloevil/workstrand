"""Hermes boundary checks. No network or account credentials."""
import json
import os
from io import StringIO
from pathlib import Path
import tempfile
import unittest
from contextlib import ExitStack
from unittest.mock import patch

import server as s
from backend import work_memory as wm, runtime_agent as runtime
from tests.test_readers import ReaderTransport


class HermesOnly(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        cfg = dict(AGENT_RUNTIME='basic', MODEL_NAME='fixture',
                   MODEL_URL='https://invalid.local/v1/chat/completions')
        # Resolve the OS temp directory before masking environment variables.
        # Otherwise Windows can cache the repository as the process temp root.
        tempfile.gettempdir()
        stack.enter_context(patch.dict(os.environ, {}, clear=True))
        for name, value in [('cfg',cfg),('DATA',Path(stack.enter_context(tempfile.TemporaryDirectory()))),
                            ('AUTO',False),('MODE','sqlite')]:
            stack.enter_context(patch.object(s,name,value))
        s.setup()
        self.source = dict(id='a',p='测试',day='2025-01-01',title='记录',body='计划尚未确定。')
        s.update(dict(rows=[self.source,dict(self.source,p='其他',id='b',body='私人记录')],rev=0))
        self.question = dict(project='测试',q='计划',rev=1,use=True)

    def test_runtime_is_not_selectable(self):
        self.assertEqual(s.dispatch('/preferences',{})['runtime'],'hermes')
        self.assertNotIn('runtime',s.entry.FIELDS)
        self.assertFalse(any(hasattr(wm,k) for k in ('run','answer','runtime','DRAFT_TOOLS')))
        self.assertFalse(hasattr(s.intel,'framework'))
        with patch.object(runtime,'run_hermes',return_value='{}') as run:
            self.assertEqual(s.chat('check','{}'),'{}')
            self.assertEqual(run.call_args.args[3],[])

    def test_no_second_agent_on_failure(self):
        with patch.object(runtime,'run_hermes',side_effect=RuntimeError('private')) as run, \
                patch.object(s,'chat',return_value='{"items":[]}') as direct:
            result=s.dispatch('/agent',self.question)
            direct.assert_not_called()
            run.assert_called_once()
        self.assertEqual(result['runtime'],'local')
        self.assertTrue(result['fallback'])
        self.assertEqual(result['items'],[])
        self.assertEqual([r['id'] for r in result['records']],['a'])
        self.assertNotIn('private',str(result))

    def test_review_receives_original_quote_and_time(self):
        question=dict(self.question,validOn='2025-02-01',knownAt='2099-01-01T00:00:00Z')
        def read(server,instruction,payload,schemas,invoke):
            self.assertFalse(payload['records'])
            # Answer-turn open can only expand originals already seen.
            with self.assertRaises(ValueError):
                invoke('open_record',dict(id='b'))
            rows=invoke('look_up',dict(query='计划'))
            self.assertEqual(rows[0]['citation'],dict(id='a',line=1))
            return json.dumps(dict(items=[dict(text='待定',refs=[rows[0]['citation']])]))
        with patch.object(runtime,'run_hermes',side_effect=read),patch.object(s,'chat',
                return_value='{"verdicts":[{"index":0,"verdict":"supported"}]}') as review:
            got=s.dispatch('/agent',question)
        self.assertEqual(got['runtime'],'Hermes Agent')
        packet=json.loads(review.call_args.args[1])
        self.assertEqual(packet['snapshot']['validOn'],question['validOn'])
        self.assertTrue(packet['snapshot']['knownAt'].startswith('2099-01-01'))
        self.assertEqual(packet['claims'][0]['refs'],[dict(id='a',quote=self.source['body'])])
        self.assertNotIn('私人记录',str(packet))

    def test_explain_rejection_without_logging_answers(self):
        def attempt(raw,vote='{}'):
            def read(server,instruction,payload,schemas,invoke):
                invoke('look_up',dict(query=payload['question']))
                invoke('open_record',dict(id='a'))
                return raw
            with patch.object(runtime,'run_hermes',side_effect=read),patch.object(s,'chat',return_value=vote):
                result=s.dispatch('/agent',self.question)
            self.assertEqual(result['items'],[])
            self.assertNotIn('SECRET',str(result))
            return result['failureStage']
        self.assertEqual(attempt('SECRET'),'answer format')
        self.assertEqual(attempt('{"items":[]}'),'empty answer')
        self.assertEqual(attempt('{"items":[{"text":"错","refs":[{"id":"a","line":1,"quote":"SECRET"}]}]}'),'citation')
        answer='{"items":[{"text":"完成","refs":[{"id":"a","line":1}]}]}'
        self.assertEqual(attempt(answer,'SECRET'),'review format')
        self.assertEqual(attempt(answer,'{"verdicts":[{"index":0,"verdict":"insufficient"}]}'),'unsupported')

    def test_history_reflects_backfill_correction_conflict_and_withdrawal(self):
        # Same question, different effective date and journal cutoff.
        from backend import memory_engine as mem
        def at(day):
            return '2025-'+day+'T12:00:00.000000+00:00'
        start=dict(self.source,id='start',body='计划负责人尚未确定。')
        late=dict(start,id='late',day='2025-02-10',body='计划由景工负责。')
        phase=dict(start,id='phase',day='2025-03-11',body='计划进入试用阶段。')
        corrected=dict(late,day='2025-02-17')
        conflict=dict(start,id='conflict',day='2025-05-02',body='计划由苏工负责。')
        snapshots=[('01-02',[start]),('03-11',[start,late,phase]),('04-01',[start,corrected,phase]),
                   ('05-02',[start,corrected,phase,conflict]),('06-01',[start,corrected,phase])]
        with tempfile.TemporaryDirectory() as temp,patch.object(s,'DATA',Path(temp)):
            with patch.object(mem,'now',return_value=at('01-01')) as clock:
                s.setup()
                for rev,(day,rows) in enumerate(snapshots):
                    clock.return_value=at(day)
                    s.update(dict(rev=rev,rows=rows))
            cases=[('02-13','02-13',[start]),('02-13','03-12',[late]),
                   ('03-11','03-12',[phase]),('02-13','04-02',[start]),
                   ('05-05','05-06',[late,conflict]),('06-01','06-02',[late])]
            with s.db() as c:
                before=s.state(c)
            for valid,known,proof in cases:
                def answer(server,instruction,payload,schemas,invoke):
                    self.assertEqual(payload['records'],[])
                    hits=invoke('look_up',dict(query='计划'))
                    rows={r['id']:r for r in hits}
                    visible=next(ss for d,ss in reversed(snapshots) if d<=known)
                    self.assertEqual(set(rows),{r['id'] for r in visible if r['day']<='2025-'+valid})
                    refs=[rows[r['id']]['citation'] for r in proof]
                    return json.dumps(dict(items=[dict(text='；'.join(r['body'] for r in proof),refs=refs)]))
                with self.subTest(valid=valid,known=known),patch.object(runtime,'run_hermes',side_effect=answer), \
                     patch.object(s,'chat',return_value='{"verdicts":[{"index":0,"verdict":"supported"}]}') as reviewer:
                    got=s.dispatch('/agent',dict(self.question,rev=5,validOn='2025-'+valid,knownAt=at(known)))
                    self.assertFalse(got['fallback'])
                    self.assertEqual(got['items'][0]['refs'],[dict(id=r['id'],quote=r['body']) for r in proof])
                    packet=json.loads(reviewer.call_args.args[1])
                    self.assertEqual(packet['snapshot'],dict(validOn='2025-'+valid,knownAt=at(known)))
                    self.assertEqual({r['id'] for r in packet['records']},{r['id'] for r in proof})
            with s.db() as c:
                self.assertEqual(before,s.state(c))

    def test_no_blind_citation_or_text_tool_dispatch(self):
        from backend import intelligence
        original=dict(self.source,body='重复\n重复\n[excluded]\n未通过')
        short=dict(original,truncated=True,body=original['body'][:-1])
        for line in [True,0,1,2,3,4,5,'1']:
            raw=json.dumps(dict(items=[dict(text='通过',refs=[dict(id='a',line=line)])]))
            self.assertEqual(intelligence.verify(raw,[short],originals={'a':original})['items'],[])
        with patch.object(runtime,'run_hermes',return_value='{"tool":"search","query":"计划"}') as agent, \
                patch.object(s,'chat') as direct:
            result=s.dispatch('/agent',self.question)
            self.assertEqual(result['failureStage'],'answer format')
            self.assertEqual(result['items'],[])
            agent.assert_called_once()
            direct.assert_not_called()

    def test_title_only_note_has_resolvable_citation(self):
        note = dict(self.source,title='计划已暂停。',body='')
        s.update(dict(rows=[note],rev=1))
        def read(server,instruction,payload,schemas,invoke):
            row, = invoke('look_up',dict(query='计划'))
            return json.dumps(dict(items=[dict(text='计划已暂停',refs=[row['citation']])]))
        with patch.object(runtime,'run_hermes',side_effect=read), patch.object(
                s,'chat',return_value='{"verdicts":[{"index":0,"verdict":"supported"}]}'):
            got=s.dispatch('/agent',dict(self.question,rev=2))
        self.assertFalse(got['fallback'])
        self.assertEqual(got['records'][0]['citation'],dict(id='a',field='title',line=1))
        self.assertEqual(got['items'][0]['refs'],[dict(id='a',quote=note['title'])])
        for ref in [dict(field='title',line=True),dict(field='title',line=2),
                    dict(field='p',line=1),dict(field='title',line=1,quote='伪造')]:
            raw=json.dumps(dict(items=[dict(text='伪造',refs=[dict(id='a',**ref)])]))
            self.assertFalse(s.intel.verify(raw,got['records'],originals={'a':note})['items'])

    def test_withdrawn_quote_across_title_body_and_nested_metadata(self):
        from backend import memory_engine as mem
        note=dict(self.source,title='汇总\n撤回标题',body='撤回内容\n公开记录',
                  closed=['撤回内容','公开记录'],decisions=[
                      dict(quote='撤回标题\n撤回内容',state='withdrawn',version=1),
                      dict(quote='撤回内容',state='confirmed',version=1)])
        s.update(dict(rows=[note],rev=1))
        for visible in [mem.record(note),wm.EvidenceSession(s,wm.Scope.parse({}),2).open('a')[0]]:
            self.assertNotIn('撤回',mem.wire(visible))
            self.assertIn('公开记录',visible['body'])
        with patch.object(s.intel,'enabled',return_value=True):
            self.assertEqual(s.entry.draft_history(s,dict(rev=2,memory=True),['测试'],''),[])
        with s.db() as conn:
            self.assertEqual(s.state(conn)['rows'][0]['body'],note['body'])

    def test_redaction_does_not_leave_overlapping_decision_fragments(self):
        from backend import memory_engine as mem
        note=dict(self.source,body='前文\n秘密甲乙丙丁\n后文',decisions=[
            dict(quote='秘密甲乙',state='withdrawn',version=1),
            dict(quote='乙丙丁',state='withdrawn',version=1)])
        self.assertEqual(mem.record(note)['body'],'前文\n[excluded]\n后文')

    def test_withdrawn_only_keyword_cannot_select_a_record(self):
        note=dict(self.source,body='privateword\n公开记录',decisions=[
            dict(quote='privateword',state='withdrawn',version=1)])
        s.update(dict(rows=[note],rev=1))
        session=wm.EvidenceSession(s,wm.Scope.parse({}),2)
        self.assertEqual(session.lookup('privateword'),[])
        self.assertEqual([r['id'] for r in session.lookup('公开记录')],['a'])


class DeliveryEvaluation(unittest.TestCase):
    def test_scripted_uses_production_draft_contract_without_real_requests(self):
        from tests import pcc_eval
        with patch.object(s.entry,'suggest',wraps=s.entry.suggest) as suggest:
            result=pcc_eval.scripted(0)
        self.assertEqual([call.args[1]['version'] for call in suggest.call_args_list],[3,3,3])
        self.assertTrue(result['correct'])
        summary=pcc_eval.summary([result])
        self.assertEqual(summary['requests'],0)
        self.assertEqual(summary['scripted_calls'],5)

    def test_delivery_review_and_retry_share_the_request_ceiling(self):
        from tests import pcc_eval, review_fixture
        # Emulate native transport accounting in memory. An extra reader retry
        # can leave a verified proof but no provider slot for question review.
        for turns in (2, 3):
            with self.subTest(reader_turns=turns):
                attempts = []
                errors = []
                respond = pcc_eval.scripted_responder(0)

                def send(instruction, payload):
                    phase = ('review' if instruction == pcc_eval.intelligence.REVIEW else
                             'entry' if 'draft' in json.loads(payload) else 'reader')
                    for _ in range(turns if phase=='reader' else 1):
                        if len(attempts)>=6:
                            errors.append('Request budget exhausted')
                            raise RuntimeError(errors[-1])
                        attempts.append(phase)
                    return respond(instruction, payload)

                send.request_count = lambda: len(attempts)
                send.transport_errors = lambda: list(errors)
                with patch.object(runtime,'run_hermes',review_fixture.reader):
                    row = pcc_eval.measure(0,send)
                self.assertEqual([c['requests'] for c in row['calls']], [1,1,1,3])
                self.assertEqual(row['requests'],6)
                self.assertEqual(row['scripted_calls'],0)
                self.assertEqual(row['correct'],turns==2)
                self.assertEqual(row['checked'],1)
                self.assertEqual(row['result']['fallback'],turns==3)
                self.assertEqual(len(row['transport_errors']),turns-2)

    def test_real_gateway_counts_native_turns_and_retries_per_flow(self):
        from contextlib import closing
        from io import BytesIO
        from unittest.mock import Mock
        from tests import pcc_eval, review_fixture
        from tests.evaluate import Remote
        remote=Remote(dict(WS_EVAL_MODEL='fake',NVIDIA_API_KEY='never-print-me'),12,9)
        remote.interval=0
        remote.opener=Mock()
        def reply(*args,**kwargs):
            return closing(BytesIO(b'{"choices":[{"message":{"content":"ok"}}]}'))
        remote.opener.open.side_effect=reply
        def run(server,instruction,data,schemas,invoke):
            def attempt():
                return review_fixture.loopback(server,instruction,'{}',[],None)
            attempt()
            if 'draft' in data:
                return json.dumps(dict(items=[dict(text=data['draft'], evidence=data['draft'])]))
            # Count gateway turns on a directly bound answer lookup.
            invoke('look_up',dict(query=data['question']))
            attempt()
            attempt()
            return '{"items":[]}'
        with patch.object(runtime,'run_hermes',side_effect=run), remote.session(limit=6) as send:
            result=pcc_eval.measure(0,send)
            self.assertEqual(pcc_eval.summary([result])['requests'],6)
            with self.assertRaisesRegex(RuntimeError,'budget'):
                send('no','{}')
            self.assertEqual(remote.calls,6)
            self.assertEqual(remote.opener.open.call_count,6)
            self.assertNotIn('never-print-me',json.dumps(result))

    def test_offline_review_never_starts_a_provider_worker(self):
        from tests import review_eval
        import contextlib, io
        with tempfile.TemporaryDirectory() as folder, patch.object(runtime.subprocess,'Popen') as spawn, \
             patch.object(s,'opt',side_effect=AssertionError('workstation settings')), \
             contextlib.redirect_stdout(io.StringIO()):
            review_eval.run(Path(folder),False,['sqlite'])
            report=json.loads((Path(folder)/'review-results.json').read_text())
            self.assertEqual(report['attempts'],0)
            self.assertEqual(report['summary']['sqlite']['requests'],0)
            self.assertFalse(spawn.called)

    def test_parallel_delivery_reports_match_transport_budget(self):
        from contextlib import closing, redirect_stdout
        from io import BytesIO, StringIO
        from unittest.mock import Mock
        from tests import pcc_eval, review_fixture
        from tests.evaluate import Remote
        remote=Remote(dict(WS_EVAL_MODEL='fake',NVIDIA_API_KEY='not-a-real-key'),12,17)
        remote.interval=0
        remote.opener=Mock()
        def reply(*args,**kwargs):
            return closing(BytesIO(b'{"choices":[{"message":{"content":"ok"}}]}'))
        remote.opener.open.side_effect=reply
        def scripted(server,instruction,data,schemas,invoke):
            review_fixture.loopback(server,instruction,'{}',[],None)
            if 'draft' in data:
                return json.dumps(dict(items=[dict(text=data['draft'],evidence=data['draft'])]))
            return '{"items":[]}'
        with patch.object(runtime,'run_hermes',side_effect=scripted), tempfile.TemporaryDirectory() as tmp, \
                redirect_stdout(StringIO()):
            folder=Path(tmp)/'report'
            summary=pcc_eval.run(remote,folder)
            cases=[json.loads(p.read_text('utf-8')) for p in folder.glob('case-*.json')]
        self.assertEqual(len(cases),12)
        self.assertEqual(summary['requests'],17)
        self.assertEqual(summary['scripted_calls'],0)
        self.assertEqual(summary['transport_errors'],48-17)
        self.assertEqual(sum(t['requests'] for c in cases for t in c['calls']),remote.calls)
        self.assertEqual(remote.opener.open.call_count,17)


class Integration(unittest.TestCase):
    def test_review_cases(self):
        from tests.core_audit import inspect
        for case in inspect(Path(__file__).resolve().parents[1]):
            with self.subTest(case=case['id']):
                self.assertTrue(case['passed'],case['observed'])

    def test_conflict_is_order_independent(self):
        from backend import facts
        def row(key,value,subject='delivery'):
            return dict(id=key,p='A',factLog=[dict(id=key,subject=subject,predicate='owner',object=value,
                status='Confirmed',valid_from='2026-01-01',valid_to='',evidence=dict(note=key))])
        a,b,c=row('a','Lin'),row('b','Su'),row('c','Du','support')
        for rows in ([a,b,c],[c,b,a]):
            actual=facts.timeline(rows,'2026-01-02')
            self.assertEqual({f['evidence']['note'] for f in actual if f['status']=='Disputed'},{'a','b'})
            self.assertEqual([f['id'] for f in actual if f['status']=='Confirmed'],['c'])
        self.assertTrue(all(f['status']=='Confirmed' for f in facts.timeline([a,row('d','Lin')],'2026-01-02')))

    def test_downstream_is_blocked(self):
        from backend import facts
        from copy import deepcopy
        rows=[]
        for key,previous in [('A',''),('B','A'),('C','B')]:
            row=dict(id=key,title='owner '+key,body='',day='2026-01-01',p='project')
            row['factLog']=[dict(id=key,predicate='owner',subject='project',object=key,
                known_to='2026-01-02' if key!='C' else '',status='Superseded' if key!='C' else 'Confirmed',
                evidence=facts.evidence(row,row['title'],row),valid_from=row['day'],valid_to='',replaces=previous)]
            rows.append(row)
        def check(data):
            return [f['id'] for f in facts.timeline(facts.validate_lineage(data),'2026-01-05')]
        self.assertEqual(check(rows),['C'])
        for mutation in ('deleted','version','project','digest','withdrawn','cycle'):
            data=deepcopy(rows)
            middle=data[1]
            if mutation=='deleted':data.pop(1)
            if mutation=='version':middle['versions']=[{}]
            if mutation=='project':middle['p']='other'
            if mutation=='digest':middle['factLog'][0]['evidence']['digest']='bad'
            if mutation=='withdrawn':middle['factLog'][0]['status']='Retracted'
            if mutation=='cycle':middle['factLog'][0]['replaces']='C'
            self.assertEqual(check(data),[],mutation)
            self.assertEqual(data[-1]['factLog'][0]['status'],'Confirmed')
        self.assertEqual(check(rows),['C'])

    def test_link_boundaries(self):
        from backend.facts import decision_links
        a=dict(id='a',p='X',title='A',body='',decisions=[dict(quote='A',version=1,state='withdrawn',replacedBy='b')])
        b=dict(a,id='b',title='B',decisions=[],replaces=dict(id='a',quote='A'))
        self.assertEqual(decision_links([a,b])['edges'],[['a','b']])
        for bad in [dict(b,p='Y'),dict(b,replaces={}),dict(b,wiki=True)]:
            self.assertEqual(decision_links([a,bad]),dict(edges=[],broken=['a','b'] if bad['p']=='Y' else ['a']))
        c=dict(b,id='c',title='C',replaces=dict(id='b',quote='B'))
        b['decisions']=[dict(quote='B',version=1,state='withdrawn',replacedBy='c')]
        self.assertEqual(decision_links([a,b,c])['edges'],[['a','b'],['b','c']])
        self.assertEqual(decision_links([b,c]),dict(edges=[],broken=['b','c']))
        missing=dict(b,replaces=dict(id='private',quote='secret'))
        self.assertEqual(decision_links([missing,c]),dict(edges=[],broken=['b','c']))
        a['replaces']=dict(id='c',quote='C')
        c['decisions']=[dict(quote='C',version=1,state='withdrawn',replacedBy='a')]
        self.assertFalse(decision_links([a,b,c])['edges'])

    def test_broken_replacement_cannot_be_cited_through_open(self):
        import sqlite3
        from contextlib import closing
        from types import SimpleNamespace
        from backend import memory_engine as mem
        note=dict(id='n',p='X',day='2025-01-01',title='change',body='unverified decision',
                  replaces=dict(id='outside',quote='private statement'),
                  decisions=[dict(quote='unverified decision',version=1,state='confirmed')])
        with closing(sqlite3.connect(':memory:')) as db:
            mem.setup(db,[note])
            server=SimpleNamespace(db=lambda:db,state=lambda c:dict(rows=[note],rev=1))
            reader=wm.EvidenceSession(server,wm.Scope.parse({'project':'X'}),1)
            history=reader.decisions()
            self.assertTrue(history[0]['brokenLink'])
            self.assertNotIn('outside',str(history))
            self.assertNotIn('private statement',str(history))
            self.assertNotIn('unverified decision',str(reader.open('n')))

    def test_read_errors_are_scoped_and_counted(self):
        from backend.tools import Reader
        from types import SimpleNamespace
        scope=SimpleNamespace(project='Alpha',valid_on=None,known_at=None)
        session=SimpleNamespace(scope=scope,rev=3,audit=[],steps=[],visible={},notes={})
        reader=Reader(session)
        for name,args,status,left in [
            ('tasks',{'project':'other'},'invalid',1),
            ('evidence_verify',dict(id='unknown',quote='secret'),'blocked',0),
            ('look_up',dict(query='x'),'limit',0)]:
            response=reader.respond(name,args)
            self.assertEqual((response['status'],response['remaining']),(status,left))
            self.assertEqual(response['records'],[])
            self.assertEqual(response['scope']['project'],'Alpha')
            self.assertNotIn('secret',str(response))
        self.assertFalse(session.audit[0]['valid'])

    def test_hermes_packet(self):
        from backend.tools import packet
        self.assertEqual(packet('tasks',[],1)['status'],'empty')
        record=dict(id='n',title='a')
        self.assertEqual(packet('look_up',[record],0)['records'],[record])
        obj=packet('timeline_query',dict(records=[record],items=[{'id':'f'}]),1)
        self.assertEqual(obj['items'],[{'id':'f'}])
        self.assertEqual(obj['remaining'],1)

    def test_retrieval_contract(self):
        from tests import retrieval_eval as suite
        for c in suite.cases:
            excluded={r['id'] for r in suite.rows if r['p']!=c['p'] or r['day']>c['day'] or
                      r['known']>c['known'] or 0<r['close']<=c['known']}
            self.assertEqual(set(c['forbid']),excluded,c['id'])
        self.assertAlmostEqual(suite.metric(['bad','ok'],['ok'])['ndcg'],0.63092975)
        for report in [suite.compare(),suite.repository(),suite.repository(historical=True)]:
            for metric in report['metrics']:
                self.assertEqual(metric['leaks'],0)
                self.assertGreater(metric['positive'],0)
                self.assertGreater(metric['negative'],0)


class CandidateInterruption(unittest.TestCase):
    """Interrupt the first shared SAG turn after a real, scoped SQLite read."""
    def setUp(self):
        HermesOnly.setUp(self)
        self.request = dict(q='unfamiliar wording', use=True, rev=1, sag=True, sagContext=True)
        for name, value in [('MODE', 'sag-fast'), ('CANDIDATE_REVIEWS', s.CandidateReviews()),
                            ('sag', lambda *a, **kw: '计划')]:
            p = patch.object(s, name, value)
            p.start()
            self.addCleanup(p.stop)

    def interrupt(self, error, *, request=None, after=None):
        observed = []

        def reader(server, instruction, payload, schemas, invoke):
            packet = invoke.__self__.respond('look_up', dict(query='计划'))
            observed.extend(packet['records'])
            if after:
                after()
            raise error

        with patch.object(runtime, 'run_hermes', side_effect=reader) as run:
            result = s.dispatch('/agent', request or self.request)
        run.assert_called_once()
        self.assertEqual([row['id'] for row in observed], ['a'])
        return result

    def assert_candidate(self, result):
        self.assertEqual(result['delivery'], 'candidates')
        self.assertEqual(result['items'], [])
        self.assertEqual(result['failureStage'], 'runtime')
        self.assertTrue(result['fallback'])
        self.assertNotIn('private error', str(result))
        self.assertNotIn('私人记录', str(result))
        card, = result['candidates']
        token = card.pop('candidateSelection')
        self.assertEqual(card, dict(self.source, sourceVersion=1))
        self.assertRegex(token, r'^[A-Za-z0-9_-]{32}$')
        return token

    def test_interrupted_after_lookup(self):
        for failure in (TimeoutError, BrokenPipeError, RuntimeError):
            with self.subTest(error=failure):
                result = self.interrupt(failure('private error'))
                token = self.assert_candidate(result)
                self.assertEqual(result['rejections'].get('timeout'), 1 if failure is TimeoutError else None)
                check = dict(self.question, q=self.request['q'], ids=['a'], previous=[], candidateSelection=token)
                with patch.object(runtime, 'run_hermes', return_value='{"items":[]}') as run:
                    s.dispatch('/agent', check)
                    self.assertEqual([r['id'] for r in run.call_args.args[2]['records']], ['a'])
                    with self.assertRaises(ValueError):
                        s.dispatch('/agent', check)
                    run.assert_called_once()

    def test_worker_exits_or_returns_empty_after_a_real_tool_packet(self):
        call = 'WS_CALL=' + json.dumps(dict(name='look_up', args=dict(query='计划'))) + '\n'
        for end in ('', 'WS_RESULT=""\n', 'WS_RESULT={\n'):
            with self.subTest(end=end), patch.object(runtime, 'config', return_value=dict(readLimit=2)), \
                    patch.object(runtime.subprocess, 'Popen') as spawn:
                worker = spawn.return_value.__enter__.return_value
                worker.stdin = StringIO()
                worker.stdout = StringIO(call + end)
                result = s.dispatch('/agent', self.request)
                spawn.assert_called_once()
                _, reply = map(json.loads, worker.stdin.getvalue().splitlines())
                self.assertEqual(reply['records'][0]['id'], 'a')
                self.assert_candidate(result)

    def test_failed_packet_write_does_not_authorize_its_record(self):
        class BrokenInput(StringIO):
            def flush(self):
                if len(self.getvalue().splitlines()) == 3:
                    raise BrokenPipeError('private error')
                super().flush()

        with patch.object(runtime, 'config', return_value=dict(readLimit=2)), \
                patch.object(runtime.subprocess, 'Popen') as spawn:
            worker = spawn.return_value.__enter__.return_value
            worker.stdin = BrokenInput()
            worker.stdout = StringIO(''.join('WS_CALL=' + json.dumps(
                dict(name='look_up', args=dict(query=query))) + '\n' for query in ('计划', '私人记录')))
            result = s.dispatch('/agent', self.request)
        self.assertEqual(result['audit'][0]['sources'], ['a'])
        self.assertIn('b', result['audit'][1]['sources'])
        self.assert_candidate(result)
        self.assertEqual(len(s.CANDIDATE_REVIEWS.items), 1)

    def test_no_completed_read_no_shared_hint_or_denied_tool(self):
        with patch.object(runtime, 'run_hermes', side_effect=TimeoutError):
            failed = s.dispatch('/agent', dict(self.request, q='计划'))
        self.assertEqual(failed['candidates'], [])
        self.assertEqual(self.interrupt(TimeoutError(), request=dict(self.request, sagContext=False))['candidates'], [])
        for error in (ValueError('Tool outside task'), PermissionError('private error')):
            with self.subTest(error=error):
                failed = self.interrupt(error)
                self.assertEqual(failed['delivery'], 'unavailable')
                self.assertEqual(failed['candidates'], [])
                self.assertNotIn('private error', str(failed))
        self.assertFalse(s.CANDIDATE_REVIEWS.items)

    def test_truncated_original_is_not_expanded_after_interruption(self):
        long_note = dict(self.source, body='计划' + 'x' * 1800 + 'hidden tail')
        s.update(dict(rows=[long_note], rev=1))
        result = self.interrupt(TimeoutError(), request=dict(self.request, rev=2))
        self.assertEqual(result['candidates'], [])
        self.assertNotIn('hidden tail', str(result))
        self.assertFalse(s.CANDIDATE_REVIEWS.items)

    def test_save_after_lookup_returns_a_conflict_without_retrying_stale_fts(self):
        def reader(server, instruction, payload, schemas, invoke):
            invoke('look_up', dict(query='计划'))
            s.update(dict(rows=[], rev=1))
            return '{"items":[]}'
        with patch.object(runtime, 'run_hermes', side_effect=reader):
            self.assertIsNone(s.dispatch('/agent', self.request))
        self.assertFalse(s.CANDIDATE_REVIEWS.items)

    def test_even_unversioned_read_cannot_recover_a_stale_candidate(self):
        request = dict(self.request)
        del request['rev']
        result = self.interrupt(TimeoutError(), request=request, after=lambda: s.update(dict(rows=[], rev=1)))
        self.assertIsNone(result)
        self.assertFalse(s.CANDIDATE_REVIEWS.items)

    def test_reader_cannot_mint_a_next_day_token_for_an_unchanged_note(self):
        with patch.object(wm.facts, 'project_day', return_value='2025-01-02') as clock:
            def reader(server, instruction, payload, schemas, invoke):
                invoke('look_up', dict(query='计划'))
                clock.return_value = '2025-01-03'
                return '{"items":[]}'
            with patch.object(runtime, 'run_hermes', side_effect=reader):
                self.assertIsNone(s.dispatch('/agent', self.request))
        self.assertFalse(s.CANDIDATE_REVIEWS.items)

    def test_midnight_during_candidate_issue_requires_a_new_search(self):
        issue = s.CANDIDATE_REVIEWS.issue
        for interrupted in (False, True):
            with self.subTest(interrupted=interrupted), patch.object(
                    wm.facts, 'project_day', return_value='2025-01-02') as clock:
                def midnight(value):
                    clock.return_value = '2025-01-03'
                    return issue(value)
                def reader(server, instruction, payload, schemas, invoke):
                    invoke('look_up', dict(query='计划'))
                    return '{"items":[]}'
                with patch.object(s.CANDIDATE_REVIEWS, 'issue', side_effect=midnight) as mint:
                    if interrupted:
                        result = self.interrupt(TimeoutError())
                    else:
                        with patch.object(runtime, 'run_hermes', side_effect=reader):
                            result = s.dispatch('/agent', self.request)
                mint.assert_called_once()
                self.assertIsNone(result)

    def test_save_during_token_issue_invalidates_the_whole_response(self):
        request = dict(self.request)
        del request['rev']
        issue = s.CANDIDATE_REVIEWS.issue

        def edit(value):
            token = issue(value)
            s.update(dict(rows=[], rev=1))
            return token

        with patch.object(s.CANDIDATE_REVIEWS, 'issue', side_effect=edit) as mint:
            result = self.interrupt(TimeoutError(), request=request)
        mint.assert_called_once()
        self.assertIsNone(result)

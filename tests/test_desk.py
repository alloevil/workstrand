"""Offline smoke test. No user data, model access or SAG installation required."""
import json, tempfile, threading, time, unittest
from tests.review_fixture import scripted
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch, Mock
import server as s

@contextmanager
def extraction_worker():
    # Join before the temporary database and mocked model leave scope.
    stop = threading.Event()
    with patch.object(s, 'SIGNAL', threading.Event()):
        s.setup()
        thread = threading.Thread(target=s.worker, args=(stop,), daemon=True)
        thread.start()
        try:
            yield
        finally:
            stop.set()
            s.SIGNAL.set()
            thread.join(timeout=5)
            if thread.is_alive():
                raise AssertionError('Extraction worker did not stop')


def wait_result():
    for _ in range(100):
        with s.db() as c:
            result=s.state(c)
            if not result['pending']:
                return result
        time.sleep(.02)
    raise AssertionError('timed out')

class Test(unittest.TestCase):
    def test_local(self):
        sample=dict(id='test',title='内容评审',body='待办：补齐样本。',day='2026-12-08',time='10:00',p='FAQ',wiki=False)
        reply=json.dumps(dict(summary='需补样本',todo=['补齐样本','凭空猜测']))
        with tempfile.TemporaryDirectory() as root, patch.object(s, 'DATA', Path(root)), \
             patch.object(s, 'AUTO', True), patch.object(s, 'chat', side_effect=[reply, TimeoutError(), reply]), \
             extraction_worker():
            a=s.update(dict(rows=[sample],rev=0))
            self.assertEqual(a['pending'],1)
            self.assertIsNone(s.update(dict(rows=[],rev=0)))
            a=wait_result()
            self.assertEqual(a['rows'][0]['knowledge']['todo'],['补齐样本'])
            a['rows'][0]['closed']=['补齐样本']
            a=s.update(a)
            self.assertEqual(a['pending'],0)
            a['rows'][0]['body']+='决定先评审。'
            a=s.update(a)
            self.assertNotIn('knowledge',a['rows'][0])
            a=wait_result()
            self.assertEqual(a['failed'],1)
            s.update(a,retry=True)
            a=wait_result()
            self.assertEqual(a['failed'],0)
            self.assertEqual(a['rows'][0]['closed'],['补齐样本'])
            self.assertEqual(a['rows'][0]['knowledge']['summary'],'需补样本')
            with s.db() as c:
                self.assertEqual(c.execute('SELECT COUNT(*) FROM backups').fetchone()[0],2)
    def test_structured_review(self):
        from workstrand import analyze
        row=dict(id='note',title='联络',body='清单交由蓝鲸周五捎来',day='2026-12-07',time='09:00',p='Pilot')
        frame=dict(quote=row['body'],mode='promise',actor='蓝鲸',topic='清单',date='周五')
        def extract(candidate):
            with patch.object(s,'chat',return_value=json.dumps(dict(summary='联络',candidate=candidate,todo=['清单']))):
                return s.extract(row)
        for change in [dict(actor='别家'),dict(date='周六'),dict(topic='蓝鲸'),dict(mode='completed'),
                       dict(quote='清单'),dict(actor=[]),dict(mode={}),dict(done=True)]:
            self.assertNotIn('candidate',extract(dict(frame,**change)))
        row['knowledge']=extract(frame)
        self.assertEqual(row['knowledge']['candidate'],frame)
        def tasks(**updates):
            return analyze([dict(row,**updates)],'Pilot','2026-12-09')['tasks']
        self.assertEqual(tasks(),[])
        review=dict(project='Pilot',day=row['day'],version=1,candidate=frame,accepted=True)
        row['interpretation']=review
        self.assertEqual(tasks()[0]['when'],'2026-12-11')
        self.assertEqual(tasks()[0]['origin'],'user')
        self.assertEqual(tasks(versions=[{}]),[])
        self.assertEqual(tasks(interpretation=dict(review,accepted=False)),[])
        self.assertEqual(tasks(body='内容已修订'),[])

    def test_sag(self):
        with patch.object(s.shutil,'which',return_value='sag.exe'),patch.object(s.subprocess,'run',return_value=Mock(returncode=0,stdout='FAQ')) as run:
            for mode in ['sag-text','sag-fast','sag-deep']:
                with patch.object(s,'MODE',mode):
                    self.assertEqual(s.sag('文章'),'FAQ')
                    self.assertEqual('-F' in run.call_args.args[0],mode=='sag-text')
                    self.assertEqual('-c' in run.call_args.args[0],mode=='sag-text')
                    self.assertEqual('--fast' in run.call_args.args[0],mode=='sag-fast')
    def test_api_format(self):
        fake=Mock()
        fake.read.return_value=b'{"choices":[{"message":{"content":"OK"}}]}'
        with patch.object(s,'opt',return_value='http://127.0.0.1/v1/chat/completions'),patch.object(s.urllib.request,'urlopen') as url:
            url.return_value.__enter__.return_value=fake
            self.assertEqual(s.chat('prompt','test'),'OK')
            self.assertEqual(json.loads(url.call_args.args[0].data)['messages'][1]['content'],'test')
    def test_synthesis(self):
        sample=dict(id='a',title='文章',body='准确率为90%',day='2026-12-09',p='FAQ',wiki=False)
        other=dict(sample,id='b',body='其他项目资料')
        ref=dict(id='a',quote='准确率为90%')
        items=[dict(text='正确',refs=[ref]),dict(text='无效',refs=[dict(id='a',quote='98%')]),
               dict(text='越界',refs=[ref,dict(id='b',quote=other['body'])])]
        with tempfile.TemporaryDirectory() as root,patch.object(s,'DATA',Path(root)),patch.object(s,'AUTO',False),patch.object(s,'chat',side_effect=scripted(lambda *_:json.dumps(dict(items=items)))) as chat:
            s.setup()
            s.update(dict(rows=[sample,other],rev=0))
            d=dict(ids=['a'],mode='topic',rev=1)
            self.assertEqual(s.synthesis(d),dict(items=items[:1],omitted=2,batches=1))
            self.assertNotIn(other['body'],chat.call_args.args[1])
            self.assertIsNone(s.synthesis(dict(d,rev=0)))
            self.assertEqual(chat.call_count,2)
class TaskJudgment(unittest.TestCase):
    def setUp(self):
        from backend.events import work_id
        self.a = dict(id='a', day='2026-12-05', time='10:00', title='明天提交审图报告', body='', p='Pine')
        self.b = dict(self.a, id='b', day='2026-12-06', title='审图报告已提交')
        self.uid = work_id(self.a, 'todo', self.a['title'])
        self.change = dict(workId=self.uid, action='completed', quote=self.b['title'])

    def task(self, rows, until='2026-12-15'):
        from workstrand import analyze
        return analyze(rows, 'Pine', until)['tasks'][0]

    def test_model_only_and_manual(self):
        from backend.task_judgment import candidates, validate
        a, b = self.a, self.b
        self.assertFalse(self.task([a, b])['done'])
        self.assertFalse(self.task([dict(a, taskMode='legacy'), b])['done'])
        self.assertFalse(self.task([a, dict(b, taskMode='legacy')])['done'])
        for wrong in [dict(b,p='Other'), dict(b,parent='missing'), dict(b,p=''), dict(b,taskAction=True)]:
            self.assertEqual(candidates(wrong, [a]), [])
        other = dict(a, id='o', p='Oak', title='明天提交私有报告')
        tasks = candidates(b, [a, b, other, dict(a, id='d', demo=True), dict(a, id='w', wiki=True)])
        self.assertEqual([t['workId'] for t in tasks], [self.uid])
        self.assertEqual(candidates(b, [dict(a, id=str(i)) for i in range(81)]), [])
        for invalid in [None, [None], [dict(self.change, action='delete')], [dict(self.change, workId=[])],
                        [dict(self.change, quote='无法定位')], [dict(self.change, action='reopened')],
                        [dict(self.change, version=1)], [self.change, self.change]]:
            with self.assertRaises(ValueError):
                validate(invalid, tasks, b['title'])
        self.assertEqual(validate([], tasks, b['title']), [])
        for text in ['我刚把审图报告提交了。','审图报告已成功提交。','审图报告我已经提交了。']:
            msg = dict(b, title=text)
            change = dict(self.change, quote=text)
            with patch.object(s,'chat', return_value=json.dumps(dict(summary='完成',taskUpdates=[change]))) as model:
                msg['knowledge'] = s.extract(msg, tasks)
                self.assertEqual(json.loads(model.call_args.args[1])['tasks'], tasks)
            self.assertTrue(self.task([msg,a])['done'])
            self.assertEqual(self.task([msg,a])['state'], 'completed')
            self.assertFalse(self.task([msg,a], a['day'])['done'])
            self.assertFalse(self.task([msg,dict(a, versions=[{}])])['done'])
            self.assertFalse(self.task([dict(msg, parent='missing'),a])['done'])
            self.assertFalse(self.task([dict(msg, ignoredEvents=[text]),a])['done'])
            self.assertFalse(self.task([dict(msg, title='另一条记录'),a])['done'])
            c = dict(b,id='c',title='更正，实际未提交',day='2026-12-07')
            self.assertTrue(self.task([a,msg,c])['done'])
            self.assertTrue(candidates(c,[a,msg])[0]['done'])
            c['knowledge'] = dict(taskUpdates=[dict(change,action='reopened',quote=c['title'],version=1)])
            self.assertFalse(self.task([a,msg,c])['done'])
            checked = dict(a,closed=[a['title']])
            self.assertEqual(candidates(c,[checked]), [])
            check = dict(quote=a['title'],day=c['day'],done=False,at='2026-12-07T11:00:00Z')
            opened = dict(a,checks=[check])
            self.assertEqual(candidates(c,[opened]), [])
            self.assertTrue(self.task([opened,msg],msg['day'])['done'])
            self.assertFalse(self.task([opened,msg])['done'])
        self.assertEqual(candidates(b,[dict(a,title='示例科技承诺周五提供复核报告')]), [])
        with patch.object(s,'chat',return_value='{"summary":"x"}') as model:
            s.extract(dict(b,body='x'*14001), tasks)
            self.assertFalse(json.loads(model.call_args.args[1])['tasks'])

    def test_ambiguous_targets_and_independent_review(self):
        from backend.task_judgment import candidates, response
        a, b = self.a, self.b
        duplicate = dict(a, id='another')
        self.assertFalse(candidates(b, [a, duplicate]))
        tasks = candidates(dict(b, parent=a['id']), [a, duplicate])
        self.assertEqual([t['workId'] for t in tasks], [self.uid])
        for malformed in ['{"taskUpdates":[],"taskUpdates":[]}', '[]', '{"a":{"b":1,"b":2}}']:
            with self.assertRaises(ValueError):
                response(malformed)
        first = json.dumps(dict(summary='private-first-answer',taskUpdates=[self.change]))
        msg = dict(b, title='审图报告已提交。等等，看错了，还没交。')
        for other in ['{"taskUpdates":[]}', '{}', TimeoutError(), 'invalid',
                      json.dumps(dict(taskUpdates=[dict(self.change, action='cancelled')]))]:
            with patch.object(s,'chat',side_effect=[first, other]) as model, self.assertRaises((TimeoutError,ValueError)):
                s.extract(msg, tasks)
            self.assertEqual(model.call_count,2)
            self.assertNotEqual(model.call_args_list[0].args[0], model.call_args_list[1].args[0])
            self.assertNotIn('private-first-answer',str(model.call_args_list[1]))
        when='2026-12-12'
        move = dict(b,title='报告改到周六再交')
        change = dict(self.change,quote=move['title'],action='rescheduled',when=when)
        def result(c):
            return json.dumps(dict(summary='test',taskUpdates=[c]))
        with patch.object(s,'chat',return_value=result(change)):
            move['knowledge']=s.extract(move,tasks)
        self.assertEqual(self.task([a,move])['when'],when)
        self.assertFalse(self.task([a,move])['done'])
        for value in ['2026-02-30',None,'2026-12-13']:
            with patch.object(s,'chat',side_effect=[result(change),result(dict(change,when=value))]), self.assertRaises(ValueError):
                s.extract(move,tasks)
        move['knowledge']['taskUpdates'][0]['when']='not a date'
        self.assertNotEqual(self.task([a,move]).get('when'),when)

    def test_offline_contract(self):
        from tests.task_eval import evaluate
        self.assertEqual(evaluate(), dict(mode='offline-contract',checked=48,wrong=[],errors=[]))
        self.assertFalse(self.task([self.a,dict(self.b,knowledge=dict(taskUpdates='bad'))])['done'])

    def test_worker_stale_result_and_restart(self):
        a,b = self.a,self.b
        late = threading.Event()
        release = threading.Event()
        def chat(_, wire):
            request = json.loads(wire)
            if request['tasks']:
                late.set()
                release.wait(5)
                return json.dumps(dict(summary='done',taskUpdates=[self.change]))
            return '{"summary":"ok"}'
        with tempfile.TemporaryDirectory() as root, patch.object(s,'DATA',Path(root)), patch.object(s,'AUTO',True), \
                patch.object(s,'chat',side_effect=chat), extraction_worker():
            s.update(dict(rows=[b,a],rev=0))
            try:
                self.assertTrue(late.wait(4))
                check = dict(day=b['day'],done=False,quote=a['title'],at='2026-12-06T12:00:00Z')
                s.update(dict(rows=[b,dict(a,checks=[check])],rev=1))
            finally:
                release.set()
            result = wait_result()
            self.assertFalse(self.task(result['rows'])['done'])
            self.assertNotIn('taskUpdates',result['rows'][0]['knowledge'])
            s.update(dict(rows=[a,dict(b,title='新内容')],rev=2))
            self.assertEqual(wait_result()['failed'],1)
            s.update(dict(rows=[a,b],rev=3))
            self.assertTrue(self.task(wait_result()['rows'])['done'])
            with patch.object(s,'chat',side_effect=TimeoutError):
                s.update(dict(rows=[a,b,dict(b,id='c',day='2026-12-08',title='审图报告重新开启')],rev=4))
                result = wait_result()
                self.assertEqual(result['failed'],1)
                self.assertTrue(self.task(result['rows'])['done'])
            s.setup()
            self.assertTrue(self.task(wait_result()['rows'])['done'])

    def test_upgrade_preserves_existing_only(self):
        a,b=self.a,self.b
        with tempfile.TemporaryDirectory() as root, patch.object(s,'DATA',Path(root)), patch.object(s,'AUTO',False):
            s.setup()
            s.update(dict(rows=[a,b],rev=0))
            with s.db() as c:
                c.execute('PRAGMA user_version=0')
            s.setup()
            with s.db() as c:
                rows=s.state(c)['rows']
            self.assertTrue(self.task(rows)['done'])
            rows[1]['title']='我已提交审图报告'
            result=s.update(dict(rows=rows,rev=1))
            self.assertFalse(self.task(result['rows'])['done'])
            self.assertNotIn('taskMode',result['rows'][1])


class EvaluationControls(unittest.TestCase):
    def test_deliberately_bad_predictions(self):
        from tests import work_eval as ws, claim_eval
        cases = ws.corpus('dev')
        chosen = [next(c for c in cases if c.action == k)
                  for k in ('unchanged', 'completed', 'rescheduled', 'cancelled', 'reopened')]
        predictions = {}
        for i, case in enumerate(chosen):
            _, pool, uid = ws.scenario(case)
            change = dict(workId=uid, quote=case.message, action='completed')
            updates = [[change], [], [dict(change, action='rescheduled', when='2028-01-01')],
                       [dict(change, workId=next(t['workId'] for t in pool if t['workId'] != uid))], []][i]
            predictions[case.message] = json.dumps(dict(summary='test', taskUpdates=updates))

        def chat(_, raw):
            data = json.loads(raw)
            self.assertEqual(set(data), {'record', 'date', 'project', 'tasks'})
            return predictions[data['record'].strip()]

        result = ws.evaluate(chosen, chat)
        self.assertEqual(result['accuracy'], 0)
        self.assertEqual(result['false_closure_rate'], .5)
        self.assertEqual(result['wrong_task'], 1)
        self.assertEqual(result['predicted_completions'], 2)
        self.assertEqual(result['completion_precision'], 0)
        self.assertEqual(result['missed_completions'], 1)
        self.assertEqual(result['errors'], 0)
        malformed = ws.evaluate(chosen[:1], lambda *_: 'invalid')
        self.assertEqual(malformed['errors'], 1)
        self.assertEqual(malformed['exact_matches'], 0)
        from tests.review_fixture import supported
        batches = claim_eval.examples()
        blind = claim_eval.evaluate(batches, lambda _, payload: supported(payload))
        self.assertFalse(blind['passed'])
        self.assertEqual(blind['precision'], 1/3)
        self.assertEqual(blind['accepted']['misattributed'], 24)
        silent = claim_eval.evaluate(batches, lambda *_: '{}')
        self.assertEqual(silent['error_batches'], 6)
        self.assertEqual(silent['missing'], 24)
        self.assertFalse(silent['passed'])

    def test_live_cli_transport(self):
        import io
        import os
        from contextlib import redirect_stdout
        from urllib.error import HTTPError
        from tests import evaluate, work_eval

        bank = work_eval.corpus('holdout')
        start = next(i for i, c in enumerate(bank) if c.action == 'completed')
        case = bank[start]
        _, _, uid = work_eval.scenario(case)
        reply = work_eval.scripted(case, uid)
        options = dict(WS_EVAL_KEY='dummy', WS_EVAL_URL=evaluate.NVIDIA, WS_EVAL_MODEL='fixture')
        with patch.dict(os.environ, options), patch('urllib.request.build_opener') as create, \
                patch('time.sleep'), redirect_stdout(io.StringIO()) as out:
            http = create.return_value.open
            http.return_value.__enter__.return_value.read.return_value = json.dumps(
                dict(choices=[dict(message=dict(content=reply))])).encode()
            evaluate.main(['--live', '--split', 'holdout', '--limit', '1', '--start', str(start)])
            result = json.loads(out.getvalue())
            self.assertEqual(result['next_offset'], start+1)
            self.assertEqual(result['result']['exact_matches'], 1)
            self.assertEqual(result['calls'], 2)
            self.assertEqual(http.call_count, 2)
            self.assertNotIn('dummy', out.getvalue())
            requests = [json.loads(call.args[0].data)['messages'] for call in http.call_args_list]
            self.assertNotEqual(requests[0][0], requests[1][0])
            self.assertEqual(requests[0][1], requests[1][1])
            self.assertEqual(json.loads(requests[0][1]['content'])['record'].strip(), case.message)
            http.side_effect = HTTPError(evaluate.NVIDIA, 429, 'private', {}, None)
            for suite in ('tasks', 'claims'):
                with self.assertRaisesRegex(SystemExit, 'HTTP 429') as failure:
                    evaluate.main(['--live', '--suite', suite, '--limit', '1'])
                self.assertNotIn('private', str(failure.exception))
            self.assertEqual(http.call_count, 4)

    def test_api_budget_and_isolation(self):
        from tests.evaluate import Remote, NVIDIA
        from unittest.mock import MagicMock
        env = dict(NVIDIA_API_KEY='dummy', WS_EVAL_MODEL='fixture')
        for extra in [dict(NVIDIA_API_KEY=''), dict(WS_EVAL_URL='http://example.invalid/chat/completions'),
                      dict(WS_EVAL_URL='https://example.invalid/v1/chat/completions')]:
            with self.assertRaises(ValueError):
                Remote(dict(env, **extra), 2, 1)
        remote = Remote(env, 2, 1)
        remote.opener = MagicMock()
        remote.opener.open.return_value.__enter__.return_value.read.return_value = (
            b'{"choices":[{"message":{"content":"ok"}}]}')
        with patch.object(s, 'opt', side_effect=AssertionError('app config used')):
            self.assertEqual(remote('check', '{}'), 'ok')
            with self.assertRaisesRegex(RuntimeError, 'budget'):
                remote('check', '{}')
        request = remote.opener.open.call_args.args[0]
        self.assertEqual(request.full_url, NVIDIA)
        self.assertEqual(request.get_header('Authorization'), 'Bearer dummy')
        self.assertNotIn(b'dummy', request.data)
        self.assertEqual(remote.opener.open.call_count, 1)
        remote = Remote(env, 2, 1)
        remote.opener = MagicMock()
        remote.opener.open.side_effect = TimeoutError('private details')
        with self.assertRaisesRegex(RuntimeError, '^TimeoutError$'):
            remote('check', '{}')


if __name__=='__main__':
    unittest.main()

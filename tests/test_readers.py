"""Integration test for the installed Hermes package with a loopback-only model."""
import json, os, sys, threading, tempfile, unittest
from concurrent.futures import ThreadPoolExecutor
from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path
from http.server import HTTPServer
from scripts import bench_agents as fake
import server as s
from backend import runtime_agent, tools, work_memory
from tests.test_upgrade import entry

class ReaderTransport(unittest.TestCase):
    """The private protocol must enforce its own limit even if a callback misreports slots."""

    def test_question_reuses_only_its_own_worker(self):
        # Simulate a tool call and an answer followed by a tool-free review.
        # Old one-shot workers still return valid results, but start twice.
        from unittest.mock import MagicMock
        packets, homes = [], []
        def spawn(*args, **kw):
            worker = MagicMock()
            homes.append(kw['cwd'])
            worker.__enter__.return_value = worker
            worker.poll.return_value = None
            replies = []
            class Input(StringIO):
                def flush(self):
                    if self.closed or not self.getvalue().strip():
                        return
                    packet = json.loads(self.getvalue().splitlines()[-1])
                    if 'instruction' not in packet:
                        return
                    packets.append(packet)
                    tag = '_' + str(packet['turn']) if 'turn' in packet else ''
                    if packet['tools']:
                        replies.append('WS_CALL'+tag+'={"name":"look_up","args":{"query":"文章"}}\n')
                        data = dict(items=[dict(text='常见问题页',refs=[dict(id='n1',quote='常见问题页')])])
                    else:
                        data = dict(verdicts=[dict(index=0,verdict='supported')],
                                    coverage=[dict(part='文章',indices=[0])])
                    replies.append('WS_RESULT'+tag+'='+json.dumps(json.dumps(data))+'\n')
            worker.stdin = Input()
            worker.stdout.readline.side_effect = lambda *_: replies.pop(0)
            return worker
        cfg = dict(MODEL_NAME='fixture', MODEL_URL='http://localhost/v1/chat/completions')
        with tempfile.TemporaryDirectory() as root, patch.object(s,'DATA',Path(root)), \
                patch.object(s,'opt',cfg.get), patch.object(s,'AUTO',False), \
                patch.object(s,'MODE','sqlite'), patch.object(runtime_agent.subprocess,'Popen',side_effect=spawn):
            s.setup()
            s.update(dict(rev=0, rows=[entry(1)]))
            for _ in range(2):
                response=s.dispatch('/agent', dict(q='文章', use=True, project='FAQ'))
                self.assertEqual(response['delivery'],'answered',response)
                self.assertFalse(Path(homes[-1]).exists())
        self.assertEqual(len(homes), 2)
        self.assertNotEqual(*homes)
        self.assertEqual([p['turn'] for p in packets], [1,2,1,2])
        self.assertEqual([p['readLimit'] for p in packets], [6,0,6,0])
        self.assertEqual([bool(p['tools']) for p in packets], [True,False,True,False])

    def test_shared_interpreter_discards_agents_handlers_and_history(self):
        registered, old_handlers, instances, closed = {}, [], [], []
        def register(name, handler, **_):
            registered[name] = handler
            old_handlers.append(handler)
        registry = SimpleNamespace(register=register, deregister=registered.pop)
        modules = {'tools.registry':SimpleNamespace(registry=registry),
                   'toolsets':SimpleNamespace(create_custom_toolset=lambda *a,**k:None)}

        class Agent:
            def __init__(self, **options):
                self.tools=[dict(function=dict(name=name)) for name in registered]
                self.instruction=options['ephemeral_system_prompt']
                instances.append(self)
            def run_conversation(self, text):
                return dict(final_response=self.instruction + ':' + text)
            def close(self):
                closed.append(self)

        modules['run_agent'] = SimpleNamespace(AIAgent=Agent)
        phases = [dict(readLimit=i%2, tools=[dict(name='tasks')] if i%2 else [],
                       turn=i, instruction=str(i), message='msg'+str(i),
                       model='fixture', key='test', baseUrl='http://localhost') for i in range(1,5)]
        with patch.dict(sys.modules,modules), patch.object(sys,'stdout',StringIO()) as channel, \
                patch.object(sys,'stdin',StringIO(''.join(json.dumps(p)+'\n' for p in phases))):
            runtime_agent.hermes()
            for expired in old_handlers:
                with self.assertRaisesRegex(ValueError,'expired'):
                    expired({})
        self.assertEqual(registered,{})
        self.assertEqual(len(set(instances)),4)
        self.assertEqual(closed,instances)
        self.assertEqual([len(i.tools) for i in instances],[1,0,1,0])
        self.assertEqual(channel.getvalue().splitlines(),
                         [f'WS_RESULT_{i}="{i}:msg{i}"' for i in range(1,5)])

    def test_review_cannot_consume_stale_frames_or_use_prior_tools(self):
        from backend.intelligence import REVIEW
        cfg=dict(MODEL_NAME='fixture',MODEL_URL='http://localhost/v1/chat/completions')
        session=SimpleNamespace(server=s,external=None)
        reader=tools.Reader(session)
        reader.answer_turn=True
        reader.attempts=4
        for extra,error in [('WS_RESULT_1="stale"',runtime_agent.ReaderInterrupted),
                            ('WS_CALL_2={"name":"tasks","args":{}}',ValueError),
                            ('changed endpoint',runtime_agent.ReaderInterrupted)]:
            with self.subTest(frame=extra), patch.object(s,'opt',cfg.get), \
                    patch.object(runtime_agent.subprocess,'Popen') as start, \
                    runtime_agent.answer_budget(s, session=session):
                process=start.return_value.__enter__.return_value
                process.stdin=StringIO()
                process.stdout=StringIO('WS_RESULT_1="ok"\n'+extra+'\n')
                result=runtime_agent.run_hermes(s,'read',{},[dict(name='tasks')],reader.invoke)
                self.assertEqual(result,'ok')
                if extra=='changed endpoint':
                    cfg['MODEL_NAME']='different'
                with self.assertRaises(error):
                    runtime_agent.run_hermes(s,REVIEW,'{}',[],None)
                start.assert_called_once()
                if extra=='changed endpoint':
                    self.assertEqual(len(process.stdin.getvalue().splitlines()),1)

    def test_completed_worker_releases_its_home_before_cleanup(self):
        # A Windows venv launcher can still own a live interpreter after printing
        # the answer. Killing the launcher first leaves the Hermes log locked.
        for stuck in (False, True):
            with self.subTest(stuck=stuck), \
                    patch.object(runtime_agent, 'config', return_value=dict(readLimit=2)), \
                    patch.object(runtime_agent.subprocess, 'Popen') as spawn:
                worker = spawn.return_value.__enter__.return_value
                worker.stdin = StringIO()
                worker.stdout = StringIO('WS_RESULT="done"\n')
                worker.poll.return_value = None

                def finish(*, timeout):
                    self.assertGreater(timeout, 0)
                    self.assertLessEqual(timeout, 3)
                    if stuck:
                        raise runtime_agent.subprocess.TimeoutExpired('worker', timeout)
                    worker.poll.return_value = 0

                worker.wait.side_effect = finish
                self.assertEqual(runtime_agent.run_hermes(s, 'review', {}, [], None), 'done')
                worker.wait.assert_called_once()
                self.assertEqual(worker.kill.call_count, int(stuck))

    def test_bound_capability_controls_the_parent_pipe(self):
        schema = next(t for t in tools.schemas() if t['name'] == 'tasks')
        call = 'WS_CALL={"name":"tasks","args":{}}\n'
        for answer, available, cap, expected in [
                (False, 2, None, 2), (True, 6, None, 6), (True, 4, None, 4), (True, 6, 1, 1)]:
            reader = tools.Reader(SimpleNamespace(external=None))
            reader.answer_turn = answer
            reader.remaining = available
            reader.attempts = available + 2
            with self.subTest(answer=answer, slots=available, cap=cap), \
                    patch.object(runtime_agent, 'config', return_value=dict(readLimit=2)), \
                    patch.object(runtime_agent.subprocess, 'Popen') as spawn, \
                    patch.object(reader, 'respond', return_value=dict(status='ok', remaining=999)) as respond:
                worker = spawn.return_value.__enter__.return_value
                worker.stdin = StringIO()
                worker.stdout = StringIO(call * (expected + 1) + 'WS_RESULT="done"\n')
                result = runtime_agent.run_hermes(
                    s, 'read', dict(readLimit=99, answer_turn=True), [schema], reader.invoke, read_limit=cap)
                self.assertEqual(result, 'done')
                config, *packets = map(json.loads, worker.stdin.getvalue().splitlines())
                self.assertEqual(config['readLimit'], expected)
                self.assertEqual(config['attemptLimit'], expected + (2 if answer else 0))
                self.assertEqual(respond.call_count, expected)
                self.assertEqual([p['remaining'] for p in packets[:-1]], list(reversed(range(expected))))
                self.assertEqual(packets[-1]['error'], 'read_limit')

    def test_duplicate_loop_finishes_even_with_unused_reads(self):
        call = 'WS_CALL={"name":"look_up","args":{"query":"FAQ"}}\n'
        with tempfile.TemporaryDirectory() as root, patch.object(s, 'DATA', Path(root)), \
                patch.object(s, 'AUTO', False), patch.object(s, 'opt', {}.get), \
                patch.object(runtime_agent, 'config', return_value=dict(readLimit=2)), \
                patch.object(runtime_agent.subprocess, 'Popen') as spawn:
            s.setup()
            s.update(dict(rev=0, rows=[entry(1)]))
            session = work_memory.EvidenceSession(s, work_memory.Scope.parse(dict(project='FAQ')), 1)
            reader = tools.Reader(session, question='文章')
            worker = spawn.return_value.__enter__.return_value
            worker.stdin = StringIO()
            worker.stdout = StringIO(call * 9 + 'WS_RESULT="done"\n')
            with patch.object(reader, 'run', wraps=reader.run) as execute:
                runtime_agent.run_hermes(s, 'read', {}, [dict(name='look_up')], reader.invoke)
            _, *packets = map(json.loads, worker.stdin.getvalue().splitlines())
        execute.assert_called_once()
        self.assertEqual(len(session.audit), 9)
        self.assertEqual(session.audit[-1]['denied'], 'read_limit')
        self.assertEqual(session.audit[-2]['stopReason'], 'attempt_limit')
        self.assertEqual([p['status'] for p in packets], ['ok'] + ['duplicate'] * 7 + ['limit'])
        self.assertTrue(all(p['remaining'] == 5 for p in packets[:7]))
        self.assertEqual(packets[7]['remaining'], 0)
        self.assertEqual(packets[7]['stopReason'], 'attempt_limit')

    def test_noncompliant_worker_cannot_loop_after_limit(self):
        call = 'WS_CALL={"name":"tasks","args":{}}\n'
        with patch.object(runtime_agent, 'config', return_value=dict(readLimit=2)), \
                patch.object(runtime_agent.subprocess, 'Popen') as spawn:
            worker = spawn.return_value.__enter__.return_value
            worker.stdin = StringIO()
            worker.stdout = StringIO(call * 2)
            with self.assertRaises(runtime_agent.ReaderInterrupted):
                runtime_agent.run_hermes(s, 'read', {}, [dict(name='tasks')], self.fail, read_limit=0)
            _, denial = map(json.loads, worker.stdin.getvalue().splitlines())
        self.assertEqual(denial['error'], 'read_limit')

    def test_worker_limits_a_parallel_burst_before_the_final_generation(self):
        callbacks = {}
        options = {}
        def register(name, handler, **kwargs):
            callbacks[name] = handler

        class Agent:
            def __init__(self, **kwargs):
                options.update(kwargs)
                self.tools = [dict(function=dict(name=name)) for name in callbacks]

            def run_conversation(self, text):
                with ThreadPoolExecutor(8) as executor:
                    replies = list(executor.map(callbacks['tasks'], [{}] * 24))
                options['step_callback']()
                options['final_tools'] = self.tools
                return dict(final_response=json.dumps(replies))

        modules = {'run_agent': SimpleNamespace(AIAgent=Agent),
                   'tools.registry': SimpleNamespace(registry=SimpleNamespace(register=register)),
                   'toolsets': SimpleNamespace(create_custom_toolset=lambda *a, **kw: None)}
        settings = dict(readLimit=6, attemptLimit=8, tools=[dict(name='tasks')], instruction='read',
                        message={}, baseUrl='http://127.0.0.1', model='test', key='fixture')
        for accepted in (['ok'] * 6, ['ok', 'duplicate', 'duplicate'] + ['ok'] * 5,
                         ['ok'] + ['duplicate'] * 7):
            packets = ''.join(json.dumps(dict(status=status)) + '\n' for status in accepted + ['limit'])
            with self.subTest(accepted=accepted), patch.dict(sys.modules, modules), \
                    patch.object(sys, 'stdout', StringIO()) as channel, \
                    patch.object(sys, 'stdin', StringIO(json.dumps(settings) + '\n' + packets)):
                runtime_agent.hermes()
            self.assertEqual(options['max_iterations'], 9)
            self.assertEqual(options['final_tools'], [])
            *requests, final = channel.getvalue().splitlines()
            self.assertEqual(len(requests), len(accepted) + 1)  # One refusal reaches parent audit.
            responses = json.loads(json.loads(final.split('=', 1)[1]))
            statuses = [json.loads(reply)['status'] for reply in responses]
            self.assertCountEqual(statuses, accepted + ['limit'] * (24 - len(accepted)))


def run():
    mode="hermes"
    with tempfile.TemporaryDirectory() as root, HTTPServer(('127.0.0.1',0),fake.Model) as endpoint:
        threading.Thread(target=endpoint.serve_forever,daemon=True).start()
        cfg=dict(MODEL_URL='http://127.0.0.1:%d/v1/chat/completions'%endpoint.server_port,MODEL_NAME='test',
                 MODEL_KEY='fixture',HERMES_PYTHON=os.getenv('HERMES_PYTHON',sys.executable))
        with patch.object(s,'DATA',Path(root)),patch.object(s,'AUTO',False),patch.object(s,'opt',side_effect=lambda k,d='':cfg.get(k,d)):
            s.setup()
            s.update(dict(rev=0,rows=[entry(1),{**entry(2),'p':'Outside','body':'private hidden facts'}]))
            # Exercise transport with a full question that actually hits the title.
            for fake.query,fake.quote,expected in [('文章','常见问题页',1),('Other','不存在',0)]:
                fake.calls.clear()
                result=s.dispatch('/agent',dict(project='FAQ',q='文章',use=True))
                assert result['runtime']=='Hermes Agent',(mode,result['runtime'])
                assert len(result['items'])==expected
                assert len(fake.calls)==2+expected
                from backend.tools import NAMES, PROPOSALS
                assert 'look_up_more' not in NAMES
                expected_tools = {k for k,v in NAMES.items() if v not in PROPOSALS} | {'check_evidence', 'look_up_more'}
                assert {t['function']['name'] for t in fake.calls[0]['tools']} == expected_tools
                assert 'private hidden facts' not in str(fake.calls)
                assert result['steps'][0]['count']==expected
                assert 'ws.read.v1' in str(fake.calls[1]['messages'])
                if not expected:
                    assert not result['items'] and result['records'][0]['id']=='n1'
            print(mode,'scoped tool, citations and rejection OK')
            fake.calls.clear()
            fake.query,fake.quote='FAQ','常见问题页'
            result=s.dispatch('/agent',dict(project='FAQ',q='文章',use=True))
            assert not result['items'] and result['candidates'][0]['issues']==['query_provenance']
            fake.calls.clear()
            fake.extra_reads=True
            fake.query='文章'
            result=s.dispatch('/agent',dict(project='FAQ',q='文章',use=True))
            assert result['runtime']=='Hermes Agent' and not result['fallback'],result
            assert result['items'][0]['refs'][0]['id']=='n1'
            assert len(fake.calls)==4 and fake.calls[2].get('tools')
            assert 'private hidden facts' not in str(fake.calls)
            # The extra batch includes one out-of-scope, never offered ID.
            # Parallel workers may deliver the two calls in either order.
            assert len(result['audit'])==3 and sum(step['valid'] for step in result['audit'])==2
            denied, = [step for step in result['audit'] if not step['valid']]
            assert denied['tool']=='evidence.get' and denied['denied']=='unseen'
            replies=[m['content'] for m in fake.calls[2]['messages'] if m['role']=='tool']
            assert 'read_limit' not in str(replies) and '"n2"' not in str(replies)
            assert 'n2' not in {row['id'] for row in result['records']}
            print(mode,'three calls, unseen expansion denied, scoped originals preserved')
        endpoint.shutdown()

if __name__ == '__main__':
    run()

"""End-to-end contracts for the shared Workstrand Core. No model or user data."""
import io
import json
import runpy
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import server as s
from tests.review_fixture import reader
from backend import memory_engine as mem, runtime_agent


def stamp(day):
    return '2026-04-%02dT12:00:00.000000+00:00' % day


def note(key='n', project='星桥'):
    return dict(id=key, p=project, day='2026-04-08', title='补录',
                body='4 月 5 日开始由林工负责星桥项目，今天正式进入试用阶段。', closed=[])


class Core(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        for p in (patch.object(s, 'DATA', Path(temp.name)), patch.object(s, 'AUTO', False),
                  patch.object(s, 'cfg', {}), patch.object(mem, 'now', return_value=stamp(8))):
            p.start()
            self.addCleanup(p.stop)
        s.setup()
        outside = dict(note('other', '海桥'), body='PRIVATE')
        self.rows = s.update(dict(rev=0, rows=[note(), outside]))['rows']
        self.owner = dict(subject='星桥', predicate='owner', object='林工',
                          valid_from='2026-04-05', quote='4 月 5 日开始由林工负责星桥项目')
        self.phase = dict(subject='星桥', predicate='phase', object='试用',
                          valid_from='2026-04-08', quote='今天正式进入试用阶段')
        self.request = dict(rev=1, project='星桥', id='n', changes=[self.owner, self.phase])
        self.scope = dict(project='星桥', validOn='2026-04-06', knownAt=stamp(9))

    def confirm(self, **fields):
        return s.dispatch('/facts', dict(self.request, confirm=True, **fields))

    def call(self, name='timeline.query', args=None, **scope):
        return s.dispatch('/core', dict(scope=dict(self.scope, **scope), tool=name, args=args or {}))['result']

    def test_bitemporal_evidence_and_scope(self):
        preview = s.dispatch('/facts', self.request)
        self.assertEqual(self.call(), [])
        accepted = self.confirm()
        self.assertEqual(accepted['rev'], 2)
        self.assertEqual(preview['changes'][0]['status'], 'Proposed')
        self.assertEqual(self.call(knownAt=stamp(6)), [])
        self.assertEqual(self.call(ids=[]), [])
        self.assertEqual(self.call(project='海桥'), [])
        self.assertEqual(self.call(start='2026-04-07'), [])
        self.assertEqual([x['object'] for x in self.call(validOn='2026-04-08')], ['林工','试用'])
        owner, = self.call()
        self.assertEqual(owner['status'], 'Confirmed')
        self.assertEqual(owner['evidence']['quote'], self.owner['quote'])
        self.assertEqual(owner['known_from'], stamp(8))
        q = dict(self.scope, q='林工', use=False)
        row, = s.dispatch('/agent', q)['records']
        self.assertIn('林工', row['body'])
        self.assertNotIn('试用', str(row))
        self.assertNotIn('试用', str(self.call('evidence.get', dict(id='n'))))
        self.assertEqual(self.call('evidence.get', dict(id='other')), [])
        self.assertEqual(self.call('entity.resolve', dict(query='林工'))[0]['project'], '星桥')
        graph = s.dispatch('/ontology', dict(project='星桥', day='2026-04-06', knownAt=stamp(9)))
        self.assertEqual([e['predicate'] for e in graph['edges'] if e['predicate'] in ('owner','phase')], ['owner'])
        self.assertNotIn('试用', str(graph))
        self.assertNotIn('林工', str(s.dispatch('/ontology',dict(project='星桥',day='2026-04-06',knownAt=stamp(6)))))
        s.setup()
        self.assertEqual(self.call(), [owner])

    def test_fail_closed_atomic_and_stale(self):
        for bad in [dict(quote='不存在'),dict(valid_to='2026-04-08'),dict(valid_from='2026-02-29'),
                    dict(object='已验收'),dict(status='Confirmed'),dict(known_from=stamp(3))]:
            with self.assertRaises(ValueError):
                self.confirm(changes=[self.owner, dict(self.phase, **bad)])
        with self.assertRaises(ValueError):
            self.confirm(project='海桥')
        self.assertEqual(self.call(), [])
        self.confirm()
        self.assertIsNone(self.confirm())
        with self.assertRaises(ValueError):
            self.confirm(rev=2)
        for tool,args in [('save', {}),('memory.search', {'query':'a','project':'海桥'}),
                          ('timeline.query', {'knownAt':stamp(10)}), ('evidence.get', {'id':None})]:
            with self.assertRaises(ValueError):
                self.call(tool,args)
        with s.db() as c:
            current = s.state(c)
        current['rows'][0]['body']='已更正'
        with patch.object(mem, 'now', return_value=stamp(10)):
            s.update(current)
        self.assertFalse(self.call(knownAt=stamp(11)))
        self.assertEqual(len(self.call()), 1)
        with s.db() as c:
            c.execute("UPDATE journal SET hash='changed' WHERE seq=1")
        with self.assertRaises(ValueError):
            self.call()

    def test_revision_intervals_and_compare(self):
        self.confirm()
        first = self.call()[0]
        correction = dict(self.owner, replaces=first['id'], valid_from='2026-04-06',
                          valid_to='2026-04-08', reason='核对生效日')
        with patch.object(mem, 'now', return_value=stamp(10)):
            self.confirm(rev=2, changes=[correction])
        self.assertEqual(self.call(validOn='2026-04-05'),[first])
        self.assertEqual(self.call(validOn='2026-04-05',knownAt=stamp(10)),[])
        self.assertEqual([x['object'] for x in self.call(validOn='2026-04-08',knownAt=stamp(10))],['试用'])
        updated, = self.call(knownAt=stamp(10))
        delta = self.call('state.compare',dict(day='2026-04-05'),knownAt=stamp(10))
        self.assertEqual(delta['added'], [updated])
        with patch.object(mem, 'now', return_value=stamp(11)):
            self.confirm(rev=3, changes=[dict(retract=updated['id'],reason='负责人待定')])
        self.assertFalse(self.call(knownAt=stamp(11)))
        self.assertEqual(self.call(knownAt=stamp(10)),[updated])
        self.assertEqual(self.call(),[first])

    def test_dependency_path_hybrid_search_and_scope(self):
        rows = [dict(note('a'),body='Vendor provides Rig'), dict(note('b'),body='Assembly needs Rig'),
                dict(note('c','海桥'),body='Private needs Rig')]
        s.update(dict(rev=1, rows=rows))
        for rev, (row, subject, kind, obj) in enumerate(zip(rows, ('Vendor','Assembly','Private'),
                                                           ('provides','dependsOn','dependsOn'), ('Rig',)*3),2):
            claim = dict(subject=subject,predicate=kind,object=obj,quote=row['body'],valid_from='2026-04-01')
            self.confirm(rev=rev,project=row['p'],id=row['id'],changes=[claim])
        path = self.call('relation.traverse',dict(entity='Vendor'))
        self.assertEqual([x['entity'] for x in path], ['Resource:Rig','Resource:Assembly'])
        hits = self.call('memory.search',dict(query='Vendor'))
        self.assertEqual([r['id'] for r in hits],['a','b'])
        self.assertEqual([r['id'] for r in self.call('memory.search',dict(query='Vendor'),ids=['a'])],['a'])
        self.assertNotIn('Private',str(self.call('memory.search',dict(query='Vendor'),project=None)))

    def test_retraction_never_leaks_and_unrelated_work_survives(self):
        self.confirm()
        key, = self.call()
        with patch.object(mem,'now',return_value=stamp(10)):
            self.confirm(rev=2,changes=[dict(retract=key['id'],reason='待核实')])
        for day in ('', '2026-04-11'):
            row, = self.call('evidence.get',dict(id='n'),validOn=day,knownAt=stamp(11))
            self.assertIn('试用',row['body'])
            self.assertNotIn('林工',str(row))
            self.assertEqual(row['title'],'补录')
        self.assertNotIn('林工',str(self.call('evidence.get',dict(id='n'),validOn='',knownAt='')))
        with s.db() as c:
            current=s.state(c)
        current['rows'][0]['factLog']=[{'forged':True}]
        with patch.object(mem,'now',return_value=stamp(12)):
            restored=s.update(current)
        self.assertNotIn('forged',str(restored))

    @patch('backend.runtime_agent.run_hermes', reader)
    def test_wiki_reuses_unaffected_paragraphs_and_evidence(self):
        s.cfg.update(AUTO_WIKI='true', MODEL_NAME='mock', MODEL_URL='http://local')
        self.confirm()
        # A confirmed fact may affect one paragraph, never another project's text.
        with s.db() as c:
            c.execute("DELETE FROM jobs WHERE p!='星桥'")
        replies = [s.dump(dict(items=[dict(text='项目背景',refs=[dict(id='n',quote='补录')])])),
                   s.dump(dict(verdicts=[dict(index=0,verdict='supported')]))]
        with patch.object(s,'chat',side_effect=replies) as chat:
            self.assertTrue(s.intel.wiki_once(s))
            page, = s.intel.editions(s,'星桥')['pages']
            self.assertEqual(len(page['items']),3)
            owner = self.call()[0]
            with patch.object(mem, 'now', return_value=stamp(10)):
                self.confirm(rev=2,changes=[dict(retract=owner['id'],reason='待确认')])
            with s.db() as c:
                c.execute("DELETE FROM jobs WHERE p!='星桥'")
            self.assertTrue(s.intel.wiki_once(s))
            new, old = s.intel.editions(s,'星桥')['pages']
            self.assertEqual(new['items'], [r for r in old['items'] if r.get('factId')!=owner['id']])
            self.assertEqual(chat.call_count, 2)
            self.assertFalse(old['current'])
            self.assertTrue(new['current'])
            self.assertFalse(s.intel.wiki_once(s))

    def test_hermes_only_sees_tool_results(self):
        self.confirm()
        s.cfg.update(AGENT_RUNTIME='hermes', MODEL_URL='https://invalid.local/chat/completions', MODEL_NAME='test')
        def reader(server, instruction, payload, tools, invoke):
            self.assertEqual(payload['records'], [])
            self.assertIn('open_record', [t['name'] for t in tools])
            # Answer-turn open can only expand originals already seen.
            with self.assertRaises(ValueError):
                invoke('open_record',dict(id='other'))
            row, = invoke('look_up', dict(query='林工'))
            self.assertNotIn('试用', str(row))
            self.assertEqual(invoke('look_up',dict(query='third')),[])
            self.assertEqual(invoke.__self__.remaining,3)
            return '{"items":[]}'
        with patch.object(runtime_agent, 'run_hermes', reader), patch.object(s,'chat',side_effect=AssertionError):
            result = s.dispatch('/agent', dict(self.scope, q='负责人是谁', use=True))
        self.assertEqual(result['runtime'], 'Hermes Agent')
        self.assertNotIn('PRIVATE', str(result))
        self.assertFalse(result['fallback'])
        self.assertEqual(len(result['records']),1)
        with patch.object(runtime_agent,'run_hermes',side_effect=RuntimeError), patch.object(s,'chat') as chat:
            result = s.dispatch('/agent', dict(self.scope, q='林工', use=True))
        chat.assert_not_called()
        self.assertEqual(result['runtime'],'local')
        self.assertTrue(result['fallback'])
        self.assertEqual(len(result['records']),1)

    def test_cli_mcp_and_reader_contract(self):
        from backend import tools, work_memory
        import workstrand
        self.confirm()
        reader = tools.Reader(work_memory.EvidenceSession(s, work_memory.Scope.parse(self.scope), 2))
        result = reader.invoke('timeline_query',{})
        self.assertEqual(result['records'][0]['id'],'n')
        self.assertEqual(result['items'],self.call())
        self.assertEqual(reader.invoke('decision_history',{}),[])
        for name,args in [('task.list',{}), ('wiki.sources',dict(query='none'))]:
            self.assertEqual(self.call(name,args),[])
        for bad in [dict(scope={'project':'星桥','rev':True}),dict(scope={'bogus':1}),dict(save=True)]:
            with self.assertRaises(ValueError):
                s.dispatch('/core',bad)
        with self.assertRaises(ValueError):
            self.call('relation.traverse',dict(entity='X'),project=None)
        with self.assertRaises(ValueError):
            self.call('state.compare', dict(day='2026-05-01'))
        fast = SimpleNamespace(tool=lambda:lambda fn:fn)
        modules = {'mcp.server.fastmcp':SimpleNamespace(FastMCP=lambda name:fast)}
        with patch.dict(sys.modules,modules):
            api = runpy.run_path('mcp_server.py')
            self.assertEqual(len(api['core_tools']()),len(tools.TOOLS))
            self.assertEqual(api['core_read']('timeline.query',{},**self.scope),self.call())
            self.assertEqual(api['search_notes']('林工','星桥')[0]['id'],'n')
            self.assertFalse(api['reviewed_decisions']('星桥'))
            self.assertEqual(api['work_context']('星桥','2026-04-06')['schema'],'workstrand/context-1')
        class Loopback:
            def open(self, request, timeout):
                self_check.assertEqual(request.host,s.HOST)
                return io.BytesIO(mem.wire(s.dispatch(request.selector,json.loads(request.data))).encode())
        self_check = self
        with patch('urllib.request.build_opener',return_value=Loopback()):
            self.assertEqual(workstrand.read_tool('timeline.query',**self.scope)['result'],self.call())
            self.assertEqual(workstrand.query('星桥','2026-04-06',rev=2)['project'],'星桥')
            argv=['workstrand.py','memory.search','林工','--project','星桥','--valid-on','2026-04-06']
            with patch.object(sys,'argv',argv), patch.object(sys,'stdout',io.StringIO()) as output:
                runpy.run_path('workstrand.py',run_name='__main__')
                self.assertEqual(json.loads(output.getvalue())['result'][0]['id'],'n')

    def test_agent_original_lookup_is_not_a_core_or_reader_run_tool(self):
        from backend import tools, work_memory
        session=work_memory.EvidenceSession(s,work_memory.Scope.parse(self.scope),1)
        reader=tools.Reader(session)
        with patch.object(mem,'embed',side_effect=AssertionError('must not reach embedding')) as embed:
            for name in (tools.ORIGINAL_LOOKUP,'memory.original'):
                with self.subTest(name=name):
                    with self.assertRaises(ValueError):
                        reader.run(name,{})
                    with self.assertRaises(ValueError):
                        self.call(name,{})
        embed.assert_not_called()
        self.assertEqual(reader.remaining,work_memory.READ_LIMIT)
        self.assertEqual(session.audit,[])
        self.assertNotIn(tools.ORIGINAL_LOOKUP,{x['name'] for x in tools.schemas()})

    def test_worker_pipe_protocol(self):
        from backend import tools
        s.cfg.update(MODEL_URL='http://localhost/v1/chat/completions', MODEL_NAME='mock')
        self.assertFalse(hasattr(runtime_agent,'run'))
        with self.assertRaises(ValueError):
            with patch.object(s,'opt',return_value='invalid'):
                runtime_agent.config(s,'prompt',{})
        with patch.object(runtime_agent.subprocess,'Popen') as popen:
            proc = popen.return_value.__enter__.return_value
            proc.stdin = io.StringIO()
            proc.stdout = io.StringIO('WS_CALL={"name":"tasks","args":{}}\nWS_RESULT="ok"\n')
            proc.poll.return_value = None
            invoke = MagicMock(return_value=[dict(id='r')])
            result=runtime_agent.run_hermes(s,'prompt',{},list(tools.schemas()),invoke)
            self.assertEqual(result,'ok')
            invoke.assert_called_once_with('tasks',{})
            self.assertEqual(json.loads(proc.stdin.getvalue().splitlines()[1]),
                             dict(contract='ws.read.v1',records=[{'id':'r'}],remaining=1,status='ok'))
            from backend.work_memory import ReadLimitError
            proc.stdin=io.StringIO()
            proc.stdout=io.StringIO('WS_CALL={"name":"tasks","args":{}}\nWS_RESULT="done"\n')
            invoke.side_effect=ReadLimitError('internal details')
            self.assertEqual(runtime_agent.run_hermes(s,'prompt',{},list(tools.schemas()),invoke),'done')
            denied=json.loads(proc.stdin.getvalue().splitlines()[1])
            self.assertEqual(denied['error'],'read_limit')
            self.assertNotIn('internal details',str(denied))
            proc.stdout=io.StringIO('WS_CALL={"name":"fact_correct","args":{}}\n')
            with self.assertRaisesRegex(ValueError,'outside task'):
                runtime_agent.run_hermes(s,'prompt',{},[next(t for t in tools.schemas() if t['name']=='tasks')],invoke)
            self.assertEqual(invoke.call_count,2)
            with self.assertRaises(ValueError):
                runtime_agent.run_hermes(s,'prompt',{},[],invoke)
        callbacks={}
        registry=MagicMock()
        registry.register.side_effect=lambda **kw:callbacks.update({kw['name']:kw['handler']})
        class Agent:
            def __init__(self,**kwargs):
                self.tools=[{'function':{'name':name}} for name in callbacks]
                self_check.assertTrue(kwargs['skip_context_files'] and kwargs['skip_memory'])
                self_check.assertEqual(kwargs['ephemeral_system_prompt'],'prompt')
                self.step=kwargs['step_callback']
            def run_conversation(self, input_text):
                self_check.assertEqual(json.loads(input_text),{})
                callbacks['tasks']({})
                self.step(1,[])
                self_check.assertTrue(self.tools)
                reply=callbacks['tasks']({})
                self.step(2,[])
                self_check.assertFalse(self.tools)
                return {'final_response':reply}
        self_check=self
        modules={'run_agent':SimpleNamespace(AIAgent=Agent),'tools.registry':SimpleNamespace(registry=registry),
                 'toolsets':SimpleNamespace(create_custom_toolset=MagicMock())}
        cfg=runtime_agent.config(s,'prompt',{})
        payload=mem.wire(dict(cfg,tools=list(tools.schemas())))+'\n[]\n[]\n'
        with patch.dict(sys.modules,modules), patch.object(sys,'stdin',io.StringIO(payload)), \
                patch.object(sys,'stdout',io.StringIO()) as out:
            runpy.run_path('backend/runtime_agent.py',run_name='__main__')
        self.assertEqual(set(callbacks),set(tools.NAMES))
        self.assertIn('WS_RESULT="[]"',out.getvalue())

    def test_corrupt_clock_is_not_replayable(self):
        self.confirm()
        with s.db() as c:
            c.execute("UPDATE journal SET ts=? WHERE seq=2",(stamp(7),))
            self.assertFalse(mem.snapshot(c)['ok'])

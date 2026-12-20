"""Real framework with a loopback fixture. No saved work or remote endpoint."""
import os,sys,tempfile,json,threading
from contextlib import ExitStack
from pathlib import Path
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from unittest.mock import patch
import server as s
from tests.test_upgrade import entry
from backend import runtime_agent, memory_engine as mem
calls=[]
class Endpoint(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def do_POST(self):
        req=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        if self.path!='/v1/chat/completions':
            print('Other route',self.path.split('?')[0][:55],list(req.keys())[:4],flush=True)
            return self.send_error(404)
        calls.append(req)
        msg={'role':'assistant','content':None}
        idx=len(calls)-1
        review=any('verdicts' in str(m.get('content')) for m in req['messages'] if m['role'] in ('system','developer')) or any(
            '"claims"' in str(m.get('content')) for m in req['messages'] if m['role']=='user')
        if review:
            msg.update(content=mem.wire(dict(verdicts=[dict(index=0,verdict='supported')])))
        elif idx<len(plan):
            msg['tool_calls']=[dict(index=i,id=f'foo_{idx}_{i}',type='function',function=dict(name=nm,arguments=mem.wire(args))) for i,(nm,args) in enumerate(plan[idx])]
        else:
            msg.update(content=mem.wire(dict(items=[dict(text='试点',refs=[dict(id='n1',quote='常见问题页')])])))
        finish='tool_calls' if 'tool_calls' in msg else 'stop'
        def chunk(**kw):
            return mem.wire(dict(id='chatcmpl-test',model='test',created=123,object='chat.completion.chunk' if req.get('stream') else 'chat.completion',choices=[dict(index=0,**kw)]))
        if req.get('stream'):
            body=('data: '+chunk(delta=msg,finish_reason=None)+'\n\ndata: '+chunk(delta={},finish_reason=finish)+'\n\ndata: [DONE]\n\n').encode()
        else:
            body=chunk(message=msg,finish_reason=finish).encode()
        self.send_response(200)
        self.send_header('Content-Type','text/event-stream' if req.get('stream') else 'application/json')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)
# Answer evidence needs a direct title hit on the complete original question.
lookup=('look_up',dict(query='文章'))
resolve=('entity_resolve',dict(query='FAQ'))
open_rec=('open_record',dict(id='n2'))
check=('check_evidence',dict(id='n1'))
timeline=('timeline_query',{})
revision=('revision_history',dict(id='n1'))
tasks=('tasks',{})
expand=('open_record',dict(id='n1'))
orig=runtime_agent.run_hermes
readers=[]
def detect(*args,**kwargs):
    if args[3]:
        readers.append(args[4].__self__)
    return orig(*args,**kwargs)
with tempfile.TemporaryDirectory() as folder, ThreadingHTTPServer(('127.0.0.1',0),Endpoint) as http,ExitStack() as stack:
    threading.Thread(target=http.serve_forever,daemon=True).start()
    stack.callback(http.shutdown)
    cfg=dict(MODEL_URL='http://127.0.0.1:%d/v1/chat/completions'%http.server_port,MODEL_NAME='test',MODEL_KEY='fixture',AGENT_RUNTIME='hermes',HERMES_PYTHON=os.environ['HERMES_PYTHON'])
    for key,value in [('DATA',Path(folder)),('AUTO',False),('MODE','sqlite'),('cfg',cfg),('opt',cfg.get)]:
        stack.enter_context(patch.object(s,key,value))
    stack.enter_context(patch.object(runtime_agent,'run_hermes',detect))
    s.setup()
    s.update(dict(rev=0,rows=[entry(1),{**entry(2),'p':'Outside','body':'DO_NOT_SEND'}]))
    scenarios = [
        ('early', [[lookup], [check]], 2),
        ('parallel-first', [[lookup, resolve], [open_rec]], 2),
        ('four-reads', [[lookup], [resolve], [timeline], [check]], 4),
        ('duplicate', [[lookup], [('look_up', dict(query='  文章  '))], [check]], 2),
        ('parallel-over', [[lookup], [check], [resolve], [timeline], [expand], [tasks, revision]], 6),
    ]
    for name, plan, expected in scenarios:
        calls.clear()
        readers.clear()
        result = s.dispatch('/agent', dict(project='FAQ', q='文章', use=True))
        assert 'DO_NOT_SEND' not in str(calls)
        assert len(readers) == 1 and readers[0].answer_turn, name
        assert result['runtime'] == 'Hermes Agent' and not result['fallback'] and result['items'], name
        assert result['items'][0]['refs'][0]['id'] == 'n1'
        assert len(calls) == len(plan) + 2, (name, len(calls))
        # The last two requests are the final generation and isolated no-tool review.
        final, review = calls[-2:]
        assert not review.get('tools')
        assert all(request.get('tools') for request in calls[:len(plan)])
        bodies = [m['content'] for m in final['messages'] if m['role'] == 'tool']
        assert any('常见问题页' in body for body in bodies), name
        assert sum(a['valid'] for a in result['audit']) == expected, (name, result['audit'])
        if name == 'parallel-over':
            assert not final.get('tools')
            assert result['audit'][-1].get('denied') == 'read_limit'
            assert any('read_limit' in body for body in bodies)
        elif name == 'parallel-first':
            # Denying an unseen ID consumes a read slot without exposing an original.
            assert len(result['audit']) == 3
            denied = result['audit'][-1]
            assert denied['tool'] == 'evidence.get' and denied['denied'] == 'unseen' and not denied['sources']
            assert 'n2' not in {row['id'] for row in result['records']}
            assert all('n2' not in body for body in bodies)
            assert final.get('tools') and readers[0].remaining == 3
        elif name == 'duplicate':
            assert any('duplicate_read' in body for body in bodies)
            assert readers[0].remaining == 4
        else:
            assert final.get('tools') and readers[0].remaining == 6 - expected
        print(name, 'reads', expected, 'requests', len(calls), flush=True)

    # Exercise the same reader with opt-in journal indexing. The CLI fixture
    # searches only Markdown captured at registration. Hermes still runs in
    # its own process against the local HTTP endpoint above.
    from tests.test_journal_sync import IndexedCLI
    from subprocess import CompletedProcess

    question = 'help center'
    def search(args, cwd, **kwargs):
        assert args[-2] == question
        docs = cli.registered[Path(cwd)]
        assert any('常见问题页' in doc and 'FAQ' in doc for doc in docs)
        return CompletedProcess(args, 0, 'fixture_hint_only FAQ', '')

    cli = IndexedCLI(search)
    hint_lookup = ('look_up', dict(query='FAQ'))
    plan = [[hint_lookup], [resolve], [check], [timeline], [expand]]
    calls.clear()
    readers.clear()
    with patch.dict(cfg, SAG_JOURNAL='1'), patch.object(s, 'MODE', 'sag-fast'), \
            patch.object(s, '_sag_command', return_value=['sag']), patch.object(s.subprocess, 'run', cli):
        hinted = s.dispatch('/agent', dict(q=question, rev=1, use=True, sag=True, sagContext=True,
                                            sagJournal=True, sagMode='sag-fast', sagIndex=True))
    assert [op for op,_,_ in cli.commands] == ['check','add','check','query','check','remove','check']
    assert not cli.registered and not cli.commands[0][1].exists()
    assert len(readers) == 1 and len(calls) == len(plan)+2
    assert [a['phase'] for a in hinted['audit']] == ['discover','bind','challenge','temporal','expand']
    assert 'external' in hinted['audit'][2]['issues']
    assert not hinted['items'] and hinted['delivery'] == 'candidates'
    assert 'fixture_hint_only' in str(calls[0]) and 'fixture_hint_only' not in str(calls[-1])
    assert 'DO_NOT_SEND' not in str(calls)
    card, = hinted['candidates']
    assert card['id'] == 'n1'

    # Selection starts a new, explicitly scoped request. No external hint or
    # previous plan is carried over, even with a positive simulated reviewer.
    calls.clear()
    readers.clear()
    plan = [[check]]
    chosen = s.dispatch('/agent', dict(q=question, rev=1, use=True, project='FAQ', ids=['n1'],
                                       candidateSelection=card['candidateSelection'], previous=[]))
    assert len(readers) == 1 and len(calls) == 3
    assert not chosen['audit'][0]['issues'] and chosen['items'][0]['refs'][0]['id'] == 'n1'
    assert 'fixture_hint_only' not in str(calls) and 'DO_NOT_SEND' not in str(calls)
    print('indexed hint, single-reader verification and scoped confirmation passed', flush=True)

    # A nonempty SAG result can still fail to locate a single original. The
    # same Hermes reader may repair that miss and must then look up the new hint.
    def alternative(args, cwd, **kwargs):
        assert any('常见问题页' in doc for doc in cli.registered[Path(cwd)])
        output = {question:'absentneedle', 'knowledge portal':'常见问题页'}[args[-2]]
        return CompletedProcess(args, 0, output, '')

    calls.clear()
    readers.clear()
    cli = IndexedCLI(alternative)
    plan = [[('look_up', dict(query='absentneedle'))],
            [('sag_repair', dict(query='knowledge portal'))], [('look_up', dict(query='常见问题页'))], [check]]
    with patch.dict(cfg, SAG_JOURNAL='1'), patch.object(s, 'MODE', 'sag-fast'), \
            patch.object(s, '_sag_command', return_value=['sag']), patch.object(s.subprocess, 'run', cli):
        recovered = s.dispatch('/agent', dict(q=question, rev=1, use=True, sag=True, sagContext=True,
                                              sagJournal=True, sagMode='sag-fast', sagIndex=True))
    assert len(readers) == 1 and len(calls) == len(plan) + 2
    assert [op for op, _, _ in cli.commands] == ['check','add','check','query','check','remove','check'] * 2
    assert not cli.registered and not any(root.exists() for _, root, _ in cli.commands)
    packets = [json.loads(m['content']) for m in calls[-2]['messages'] if m['role'] == 'tool']
    assert packets[0]['searchReceipt']['canRepair'] and not packets[0]['records']
    assert packets[1]['hint'] == '常见问题页' and packets[1]['records'] == []
    assert not packets[2]['searchReceipt']['canRepair'] and packets[2]['records'][0]['id'] == 'n1'
    assert packets[2]['records'][0]['ranks']['lexical'] == 1
    assert [p['remaining'] for p in packets] == [5,4,3,2]
    assert 'external' in packets[3]['issues'] and not calls[-1].get('tools')
    assert not recovered['items'] and recovered['delivery'] == 'candidates'
    assert [row['id'] for row in recovered['candidates']] == ['n1']
    assert 'absentneedle' not in str(calls[-1]) and 'DO_NOT_SEND' not in str(calls)
    print('empty local lookup, one SAG repair and candidate-only recovery passed', flush=True)

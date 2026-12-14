"""Run one isolated runtime at a time. No access to Workstrand's database."""
import os, sys, json, threading, subprocess, tempfile, asyncio
from pathlib import Path
from http.server import HTTPServer,BaseHTTPRequestHandler
from backend import intelligence as intel
from backend.memory_engine import wire

schema=dict(name='look_up',description='Search notes',parameters=dict(type='object',properties=dict(query=dict(type='string')),required=['query']))
record=dict(id='n1',title='FAQ',body='先验证常见问题页')
calls=[]
class Model(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_POST(self):
        req=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        if self.path!="/v1/chat/completions":return self.send_error(404)
        calls.append(req)
        first=len(calls)==1
        msg=dict(role='assistant',content=None)
        if first:
            msg.update(tool_calls=[dict(index=0,id='call_123',type='function',function=dict(name='look_up',arguments=wire(dict(query=query))))])
        else:
            msg.update(content=wire(dict(items=[dict(text='试点',refs=[dict(id='n1',quote=quote)])])))
        finish='tool_calls' if first else 'stop'
        def chunk(**kw):
            return wire(dict(id='chatcmpl-test',model='test',created=123,object='chat.completion.chunk' if req.get('stream') else 'chat.completion',choices=[dict(index=0,**kw)]))
        if req.get('stream'):
            body=('data: '+chunk(delta=msg,finish_reason=None)+'\n\ndata: '+chunk(delta={},finish_reason=finish)+'\n\ndata: [DONE]\n\n').encode()
        else:
            body=chunk(message=msg,finish_reason=finish).encode()
        self.send_response(200)
        self.send_header('Content-Type','text/event-stream' if req.get('stream') else 'application/json')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)

def look_up(query:str)->str:
    """Search notes."""
    return wire([record] if query=='FAQ' else [])
def open_record(note_id:str)->str:
    """Not available in fixture."""
    return '[]'
def decisions()->str:
    """Not available in fixture."""
    return '[]'
def run():
    if runtime=='pi':
        payload=wire(dict(record=record,baseUrl=url,schema=schema,question=question))
        return subprocess.check_output(['node',str(Path(__file__).with_name('bench_pi.mjs'))],input=payload.encode(),timeout=30).decode()
    if runtime=='maf':
        class Fixture:
            def opt(self,k):return dict(MODEL_NAME='test',MODEL_URL=url+'/chat/completions',MODEL_KEY='fixture')[k]
        return asyncio.run(intel.framework(Fixture(),'Answer with cited JSON only.',question,look_up,open_record,decisions))
    from run_agent import AIAgent
    agent=AIAgent(base_url=url,api_key='fixture',model='test',provider='custom',api_mode='chat_completions',
                  enabled_toolsets=['wsfixture'],skip_memory=True,skip_context_files=True,quiet_mode=True,
                  tool_delay=0,max_iterations=3)
    return agent.run_conversation(question)['final_response']

if __name__=='__main__':
    runtime=sys.argv[1]
    assert runtime in ('hermes','pi','maf')
    with tempfile.TemporaryDirectory() as tmp,HTTPServer(('127.0.0.1',0),Model) as server:
        url='http://127.0.0.1:%d/v1'%server.server_port
        threading.Thread(target=server.serve_forever,daemon=True).start()
        if runtime=='hermes':
            os.environ.update(HERMES_HOME=tmp,HERMES_NO_TELEMETRY='1',NO_PROXY='127.0.0.1,localhost')
            from run_agent import AIAgent
            from tools.registry import registry
            from toolsets import create_custom_toolset
            create_custom_toolset("wsfixture","Synthetic FAQ",tools=["look_up"])
            registry.register(name='look_up',toolset='wsfixture',schema=schema,handler=lambda args,**kw:look_up(args['query']))
        for question,query,quote,expect in [('试点选了什么','FAQ','常见问题页',1),('是否已上线','FAQ','已上线',0),('查另一个项目','Other','常见问题页',0)]:
            calls.clear()
            answer=run()
            assert len(calls)==2,len(calls)
            assert 'look_up' in [t['function']['name'] for t in calls[0]['tools']]
            messages=[m['content'] for m in calls[1]['messages'] if m['role']=='tool']
            assert len(messages)==1 and json.loads(messages[0])==json.loads(look_up(query)),messages
            assert len(intel.verify(answer,json.loads(messages[0]))['items'])==expect
            print(runtime,question,'PASS',flush=True)
        server.shutdown()

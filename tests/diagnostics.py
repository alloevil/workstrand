"""Opt-in, local-only diagnostics for the frozen synthetic evaluation.
No production log switch. Store answer text verbatim, never private deliberation,
credentials, headers, system messages or real notebooks.
"""
from contextlib import ExitStack, contextmanager
import hashlib
import json
from pathlib import Path
import re
import threading
import time
from unittest.mock import patch

from tests import core_eval as ev
from backend import intelligence as intel, runtime_agent, tools


def decode(body):
    """Reassemble content and tool arguments from streamed or ordinary completions."""
    text=body.decode('utf8')
    frames=([json.loads(line[5:].strip()) for line in text.splitlines()
             if line.startswith('data:') and line[5:].strip() not in ('','[DONE]')]
            if text.lstrip().startswith(('data:',':')) else [json.loads(text)])
    choices={}
    for frame in frames:
        for part in frame.get('choices',[]):
            output=choices.setdefault(part.get('index',0),dict(content='',calls={}))
            msg=part.get('delta') or part.get('message') or {}
            output['content']+=msg.get('content') or ''
            if part.get('finish_reason'):
                output['finish']=part['finish_reason']
            for i,call in enumerate(msg.get('tool_calls') or []):
                item=output['calls'].setdefault(call.get('index',i),dict(name='',arguments=''))
                if call.get('id'):
                    item['id']=call['id']
                for field in ('name','arguments'):
                    item[field]+=call.get('function',{}).get(field) or ''
    return [dict(v,calls=list(v['calls'].values())) for v in choices.values()]


class Trace:
    def __init__(self,path,credentials):
        self.file=path
        self.file.touch(exist_ok=False,mode=0o600)
        self.secrets=[s for s in credentials if s]
        self.start=time.monotonic()
        self.seq=0
        self.lock=threading.Lock()

    def add(self,event,**data):
        with self.lock:
            self.seq+=1
            row=dict(seq=self.seq,ms=round((time.monotonic()-self.start)*1000),event=event,**data)
            raw=json.dumps(row,ensure_ascii=False)
            for secret in self.secrets:
                raw=raw.replace(json.dumps(secret,ensure_ascii=False)[1:-1],'[redacted]')
            with self.file.open('a',encoding='utf8') as handle:
                handle.write(raw+'\n')

    def request(self,n,request):
        self.add('request',attempt=n,model=request['model'],stream=request.get('stream',False),
                 tools=[x.get('function',{}).get('name') for x in request.get('tools',[])],
                 toolMessages=[dict(id=m.get('tool_call_id'),content=m.get('content'))
                               for m in request.get('messages',[]) if m.get('role')=='tool'])

    def response(self,n,body):
        try:
            answers=decode(body)
        except (ValueError,TypeError,AttributeError):
            answers=[]
        self.add('response',attempt=n,choices=answers,bytes=len(body),digest=hashlib.sha256(body).hexdigest())


@contextmanager
def observe(trace,broker):
    original=runtime_agent.run_hermes
    def model(server,instruction,message,schemas,invoke):
        role='review' if instruction==intel.REVIEW else 'answer'
        trace.add('input',stage=role,payload=message)
        try:
            # Keep the bound Reader intact so its access checks still run.
            # Scoped synthesis has a separate callback, not Reader.respond.
            if schemas and callable(invoke) and not isinstance(getattr(invoke,'__self__',None), tools.Reader):
                invoke=monitor(invoke,'tool')
            text=original(server,instruction,message,schemas,invoke)
        except Exception as exc:
            trace.add('worker_error',stage=role,error=type(exc).__name__)
            raise
        trace.add('answer',stage=role,text=text)
        return text

    def monitor(fn,event):
        def wrapper(*args,**kwargs):
            info={}
            if event=='tool':
                info=dict(name=args[-2],arguments=args[-1])
            if event=='verify':
                info=dict(visible=args[1])
            try:
                value=fn(*args,**kwargs)
            except Exception as exc:
                trace.add(event,error=type(exc).__name__,**info)
                raise
            if event=='verify':
                info['rejections']=kwargs.get('rejections')
            trace.add(event,value=value,**info)
            return value
        return wrapper

    with ExitStack() as stack:
        stack.enter_context(patch.object(broker,'trace',trace))
        stack.enter_context(patch.object(runtime_agent,'run_hermes',model))
        for obj,name,event in [(tools.Reader,'respond','tool'),(intel,'verify','verify'),
                               (intel,'adjudicate','review'),(ev,'task','result')]:
            stack.enter_context(patch.object(obj,name,monitor(getattr(obj,name),event)))
        yield


def run(root,label,tags,interpreter,broker):
    if not re.fullmatch('[a-z0-9-]+',label) or not set(tags)<={x[0] for x in ev.CASES}:
        raise ValueError('Unknown run or synthetic case')
    folder=root/label
    folder.mkdir(exist_ok=False)
    paths=[Path('backend')/n for n in ('claims.py','tools.py','runtime_agent.py','intelligence.py',
           'facts.py','terminology.py','alias_search.py','answer_types.py','qualifications.py','lexicon.py','work_terms.py','work_memory.py','memory_engine.py')]+[Path('tests/core_eval.py'),Path(__file__)]
    hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    (folder/'versions.json').write_text(json.dumps(hashes,indent=2),encoding='utf8')
    with environment(broker,interpreter):
        for tag in tags:
            if broker.blocked or broker.count>=broker.limit:
                break
            _,day,known,q,*_=next(c for c in ev.CASES if c[0]==tag)
            trace=Trace(folder/(tag+'.jsonl'),[broker.key,broker.token])
            trace.add('begin',tag=tag,day=day,known=known,question=q,first=broker.count+1)
            with ev.tempfile.TemporaryDirectory() as tmp,patch.object(ev.s,'DATA',Path(tmp)),patch.object(
                    ev.mem,'now',return_value=ev.instant('2025-01-01')) as clock:
                ev.s.setup()
                (ev.sealed_snapshot if tag in ev.SEALS else ev.populate)(clock)
                with observe(trace,broker):
                    score=ev.check_case(tag,day,known,q,'hermes',broker)
                trace.add('score',score=score)
                print(label,tag,score['verdict'],score['failureStage'],broker.count,flush=True)


@contextmanager
def environment(broker,interpreter):
    with ExitStack() as stack:
        proxy=stack.enter_context(ev.ThreadingHTTPServer(('127.0.0.1',0),broker.handler()))
        # A worker can time out before the provider finishes streaming.
        # Keep the proxy alive until the final response/error is durably recorded.
        proxy.daemon_threads=False
        threading.Thread(target=proxy.serve_forever,daemon=True).start()
        stack.callback(proxy.shutdown)
        cfg=dict(DRAFT_MEMORY=True,HERMES_TIMEOUT_SECONDS=180,MODEL_NAME=ev.MODEL,MODEL_KEY=broker.token,
                 MODEL_URL='http://127.0.0.1:%d/v1/chat/completions'%proxy.server_port,
                 HERMES_PYTHON=str(interpreter))
        for k,v in [('AUTO',False),('cfg',cfg),('opt',cfg.get),('MODE','sqlite')]:
            stack.enter_context(patch.object(ev.s,k,v))
        yield


@contextmanager
def budget(root):
    import msvcrt
    root=root.resolve()
    if root==Path.cwd() or Path.cwd() in root.parents:
        raise ValueError('Keep traces outside the repository')
    root.mkdir(parents=True,exist_ok=True)
    with (root/'guard').open('a+b') as guard:
        msvcrt.locking(guard.fileno(),msvcrt.LK_NBLCK,1)
        broker=ev.Broker(root,ev.nvidia_key.obtain())
        cap=root/'limit'
        if cap.exists():
            broker.limit=min(ev.LIMIT,int(cap.read_text(encoding='ascii')))
        yield broker


if __name__=='__main__':
    import sys
    root=Path(sys.argv[1])
    with budget(root) as broker:
        run(root,sys.argv[2],sys.argv[4:],Path(sys.argv[3]).resolve(strict=True),broker)

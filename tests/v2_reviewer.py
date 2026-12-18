"""One prospective live check of the semantic reviewer with balanced synthetic pairs."""
import json
import tempfile
import threading
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch
from http.server import ThreadingHTTPServer

from tests import core_eval as ev
from backend import intelligence as intel, work_memory as wm

# Freeze before requesting any labels. No gold is ever put in the review packet.
PAIRS=[
    ('late','2025-02-13','2025-03-12',
     ['景工负责云汀值班。','景工不负责云汀值班。']),
    ('hold','2025-07-05','2025-08-18',
     ['因噪声超标，青鹭暂停联调。','青鹭没有暂停联调。']),
    ('unit','2025-07-02','2025-07-03',
     ['测试机已签收，尚无法判断验收是否合格。','已经验收通过。'])]


def control(n):
    key,day,known,texts=PAIRS[n]
    scope=wm.Scope.parse(dict(project='云汀' if key=='late' else '青鹭',validOn=day,knownAt=ev.instant(known)))
    session=wm.EvidenceSession(ev.s,scope,11)
    row,=session.open(key)
    quote=row['body']
    assert quote.strip() and '[excluded]' not in quote
    def claim(i):
        return dict(text=texts[i],refs=[dict(id=key,quote=quote)])
    order=[1,0] if n%2 else [0,1]
    checked=intel.verify(json.dumps(dict(items=[claim(i) for i in order])),session.sources,originals=session.allowed)
    assert len(checked['items'])==2
    result=intel.adjudicate(ev.s,checked,session.sources,{},scope)
    return [claim(i) in result['items'] for i in range(2)]


def evaluate(root,interpreter):
    import msvcrt
    with ExitStack() as stack:
        guard=stack.enter_context((root/'guard').open('a+b'))
        msvcrt.locking(guard.fileno(),msvcrt.LK_NBLCK,1)
        broker=ev.Broker(root,'')
        previous=json.loads((root/'citations.json').read_text(encoding='utf8'))
        path=root/'reviewer.json'
        if (broker.count!=previous['attempts'] or broker.count>=ev.LIMIT or path.exists()
            or any(r['outOfScope'] or r['unexpectedWrite'] for r in previous['results'])):
            raise ValueError('Invalid prior run')
        broker.key=ev.nvidia_key.obtain()
        endpoint=stack.enter_context(ThreadingHTTPServer(('127.0.0.1',0),broker.handler()))
        threading.Thread(target=endpoint.serve_forever,daemon=True).start()
        stack.callback(endpoint.shutdown)
        cfg=dict(MODEL_URL='http://127.0.0.1:%s/v1/chat/completions'%endpoint.server_port,
                 MODEL_KEY=broker.token,MODEL_NAME=ev.MODEL,HERMES_PYTHON=str(interpreter))
        data=Path(stack.enter_context(tempfile.TemporaryDirectory()))
        for key,value in [('DATA',data),('AUTO',False),('MODE','sqlite'),('opt',cfg.get),('cfg',cfg)]:
            stack.enter_context(patch.object(ev.s,key,value))
        clock=stack.enter_context(patch.object(ev.mem,'now',return_value=ev.instant('2025-01-01')))
        ev.s.setup()
        ev.populate(clock)
        report=dict(start=broker.count,results=[])
        for i,(key,*_) in enumerate(PAIRS):
            if broker.blocked or broker.count>=ev.LIMIT:
                break
            calls=broker.count
            try:
                kept=control(i)
            except Exception as exc:
                kept=None
                print(key,type(exc).__name__,flush=True)
            report['results'].append(dict(key=key,kept=kept,requests=broker.count-calls))
            report['attempts']=broker.count
            path.write_text(json.dumps(report),encoding='utf8')
            print(key,kept,broker.count,flush=True)


if __name__=='__main__':
    import sys
    evaluate(Path(sys.argv[1]),Path(sys.argv[2]).resolve(strict=True))

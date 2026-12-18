"""Non-blind transport diagnosis. Only retry recorded connection failures, never change first-run grades."""
import json
from pathlib import Path
import sys
import time
from tempfile import TemporaryDirectory
from unittest.mock import patch
from tests import blind_quality as b, blind_issuer as issuer, diagnostics as dx


def connection_error(events):
    return any(e['event']=='answer' and e['text'].startswith('API call failed') and
               ('Connection error' in e['text'] or '10054' in e['text']) for e in events)


def run(root,python):
    issuer.verify(root)
    scores=json.loads((root/'scores.json').read_bytes())
    target=root/'transport'
    target.mkdir(exist_ok=False)
    tasks=json.loads((root/'inputs.json').read_bytes())
    selected=[]
    for task in tasks:
        tag=task['tag']
        first=root/'runs'/(tag+'.jsonl')
        if scores[tag]=='runtime_error' and connection_error(map(json.loads,first.read_text(encoding='utf8').splitlines())):
            selected.append(task)
    audit={}
    with dx.budget(root) as broker:
        # The regular fixture uses HTTP/1.0. Compare persistent local connections
        # without changing the upstream requests, model, records or agent.
        handler=broker.handler()
        handler.protocol_version='HTTP/1.1'
        with patch.object(broker,'handler',return_value=handler),dx.environment(broker,python):
            for t in sorted(selected,key=lambda t:t['tag']):
                if broker.blocked or broker.count+5>broker.limit:break
                tag=t['tag']
                start=broker.count
                errors=len(broker.errors)
                trace=dx.Trace(target/(tag+'.jsonl'),[broker.key,broker.token])
                trace.add('begin',tag=tag,first=start+1,question=t['question'])
                with TemporaryDirectory() as tmp,patch.object(b.s,'DATA',Path(tmp)),patch.object(
                        b.mem,'now',return_value=b.instant('2026-02-01')) as clock:
                    b.s.setup()
                    try:
                        with dx.observe(trace,broker):out=b.execute(t,clock)
                        trace.add('result',value=out)
                        ok=out.get('runtime')=='Hermes Agent' and not out.get('fallback') and broker.count>start and len(broker.errors)==errors
                        if 'cutoff' in t:ok=ok and any(x['valid'] for x in out.get('audit',[]))
                    except Exception as exc:
                        trace.add('error',error=type(exc).__name__)
                        ok=False
                        if str(exc)=='Unexpected write':broker.blocked=True
                    trace.add('complete',executed=ok,requests=broker.count-start)
                    audit[tag]=ok
                    print(tag,ok,broker.count,flush=True)
    (target/'execution.json').write_bytes(issuer.encode(audit))


if __name__=='__main__':
    run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(strict=True))

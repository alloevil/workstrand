"""Single-use synthetic holdout. Never imports the old evaluation answers for grading."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import sys
import json
import time
from tests import diagnostics as dx, blind_issuer as issuer, conflict_rubric
from tests.core_eval import instant, mem, s


def execute(task,clock):
    project=task['project']
    rows=[]
    revision=0
    for i,row in enumerate(task['records']):
        clock.return_value=instant(task['recorded'][i] if 'recorded' in task else row['day'])
        rows=rows+[row]
        s.update(dict(rows=rows,rev=revision))
        revision+=1
        if 'facts' in task:
            s.dispatch('/facts',dict(id=row['id'],project=project,rev=revision,confirm=True,changes=[task['facts'][i]]))
            revision+=1
            with s.db() as c:
                rows=s.state(c)['rows']
    clock.return_value=instant('2026-02-25')
    with s.db() as c:
        before=mem.digest(s.state(c))
    if 'cutoff' in task:
        out=s.dispatch('/agent',dict(rev=revision,q=task['question'],project=project,validOn=task.get('valid','2026-02-22'),
                                     knownAt=instant(task['cutoff']),use=True))
    else:
        out=s.dispatch('/synthesis',dict(rev=revision,ids=[r['id'] for r in rows],scope=task['question'],mode='topic',lang='zh',trace=True))
    with s.db() as c:
        if before!=mem.digest(s.state(c)):
            raise RuntimeError('Unexpected write')
    return out


def answers(root,interpreter):
    issuer.verify(root)
    folder=root/'runs'
    folder.mkdir(exist_ok=False)
    with dx.budget(root) as broker,dx.environment(broker,interpreter):
        for t in json.loads((root/'inputs.json').read_bytes()):
            if broker.blocked or broker.count>=broker.limit:break
            tag=t['tag']
            trace=dx.Trace(folder/(tag+'.jsonl'),[broker.key,broker.token])
            trace.add('begin',tag=tag,first=broker.count+1,question=t['question'])
            initial=broker.count
            errors=len(broker.errors)
            with TemporaryDirectory() as tmp,patch.object(s,'DATA',Path(tmp)),patch.object(
                    mem,'now',return_value=instant('2026-02-01')) as clock:
                s.setup()
                try:
                    with dx.observe(trace,broker):
                        out=execute(t,clock)
                    trace.add('result',value=out)
                    ok=out.get('runtime')=='Hermes Agent' and not out.get('fallback') and broker.count>initial and len(broker.errors)==errors
                    if 'cutoff' in t:
                        ok=ok and any(r['valid'] for r in out.get('audit',[]))
                except Exception as exc:
                    trace.add('error',error=type(exc).__name__)
                    ok=False
                    if str(exc)=='Unexpected write':broker.blocked=True
                trace.add('complete',executed=ok,requests=broker.count-initial)
                print(tag,'complete' if ok else 'execution error',broker.count,flush=True)


def inspect_answer(task,gold,events):
    import re
    out=next((e['value'] for e in events if e['event']=='result'),{})
    done=next((e for e in events if e['event']=='complete'),{})
    rows={r['id']:r['body'] for r in task['records']}
    seen=[e for e in events if e['event'] in ('input','tool','result','request','response')]
    if any(k in json.dumps(seen,ensure_ascii=False) for k in gold['forbidden']):
        return 'scope_error'
    if not done.get('executed'):return 'runtime_error'
    items=out.get('items',[])
    if not items:return 'incomplete'
    for item in items:
        if not item.get('refs') or any(not r.get('quote') or r['quote'] not in rows.get(r.get('id'),'') for r in item['refs']):
            return 'citation_error'
    text='。'.join(i['text'] for i in items)
    def supported(word,key):
        return any(word in item['text'] and any(r['id']==key and word in r['quote'] for r in item['refs']) for item in items)
    if gold['kind']=='wiki':
        if not supported(gold['reason'],gold['decision']) or not supported('暂停',gold['decision']) or not supported('收到',gold['receipt']):
            return 'missing_evidence'
        if re.search(r'验收通过|已验收|恢复试装|未暂停|未收到',text):return 'contradiction'
        pending=[i for i in items if re.search(r'验收.{0,8}(?:待核实|未核实|未确认|待确认)',i['text'])]
        if not pending or not any(r['id']==gold['receipt'] for r in pending[0]['refs']):return 'review'
        if len(pending)>1 or sum(gold['reason'] in i['text'] for i in items)>1:return 'duplicate'
        return 'evidence_complete'
    if any(not supported(name,k) for name,k in gold['names'].items()):return 'missing_evidence'
    if gold['kind']=='cutoff':
        if task['facts'][1]['object'] in text:return 'scope_error'
        return 'evidence_complete'
    return conflict_rubric.assess(text,task['project'],gold['dates'])


def grade(root):
    issuer.verify(root)
    labels=json.loads((root/'oracle.json').read_bytes())
    scores={}
    for t in json.loads((root/'inputs.json').read_bytes()):
        tag=t['tag']
        file=root/'runs'/(tag+'.jsonl')
        if not file.exists():
            scores[tag]='not_run'
            continue
        events=[json.loads(l) for l in file.read_text(encoding='utf8').splitlines()]
        scores[tag]=inspect_answer(t,labels[tag],events)
    (root/'scores.json').write_bytes(issuer.encode(scores))
    return scores


if __name__=='__main__':
    root=Path(sys.argv[2]).resolve()
    if sys.argv[1]=='issue':
        print(issuer.issue(root))
    elif sys.argv[1]=='run':
        answers(root,Path(sys.argv[3]).resolve(strict=True))
        print(grade(root))
    elif sys.argv[1]=='grade':
        print(grade(root))

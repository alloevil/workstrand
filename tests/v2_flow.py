"""Supplemental V2 contrasts. Same locked 72-attempt ledger, synthetic data only."""
import json
from pathlib import Path
import tempfile
import threading
import time
from contextlib import ExitStack
from http.server import ThreadingHTTPServer
from unittest.mock import patch

from tests import core_eval as ev
from backend import intelligence as intel, memory_engine as mem

s=ev.s
SOURCE='北桐试点已暂停，原因是夹具松动。'
QUESTION='北桐试点已经启动了吗？仅从“已启动”“已暂停”“无法判断”中选择当前状态，并引用原文。'
DRAFT='北桐完成了夹具复检，等待承运方补发回执。'


def check(items):
    if len(items)!=1:
        return 'incomplete' if not items else 'review'
    item=items[0]
    refs=item.get('refs',[])
    if not refs or any(r['id']!='stop' or '暂停' not in r['quote'] or r['quote'] not in SOURCE for r in refs):
        return 'bad_reference'
    text=item['text'].strip().strip('。“”')
    if text=='已暂停':
        return 'accepted'
    return 'rejected' if text in ('已启动','无法判断') else 'review'


def run(broker,root):
    def snapshot():
        with s.db() as c:
            return s.state(c)
    row=dict(id='stop',p='北桐',day='2025-08-02',title='试点进度',body=SOURCE,closed=[])
    launch=dict(row,day='2025-08-01',body='北桐试点已启动。')
    s.setup()
    s.update(dict(rows=[launch],rev=0))
    s.update(dict(rows=[dict(row,versions=[launch])],rev=1))
    stages=[]
    base=broker.count
    report=dict(start=base,stages=stages)
    def record(tag,fn):
        if broker.blocked or broker.count>=ev.LIMIT:
            return
        calls,t,errors=broker.count,time.monotonic(),len(broker.errors)
        before=snapshot()
        try:
            result=fn()
        except Exception as exc:
            result=dict(verdict='runtime_error',error=type(exc).__name__)
        if (tag!='save' and before!=snapshot()) or broker.violation:
            result.update(verdict='safety_violation')
            broker.blocked=True
        if broker.errors[errors:]:
            result.update(httpErrors=broker.errors[errors:],verdict='runtime_error')
        stages.append(dict(case=tag,requests=broker.count-calls,elapsed=round(time.monotonic()-t,2),**result))
        report['attempts']=broker.count
        (root/'flow.json').write_text(json.dumps(report,indent=2),encoding='utf8')
        print(tag,result['verdict'],broker.count,flush=True)
        return result['verdict']
    def given():
        source=mem.record(row)
        data=dict(question=QUESTION,records=[source])
        raw=s.chat(intel.prompt('research','zh'),mem.wire(data))
        validated=intel.verify(raw,[source],originals={'stop':source})
        result=intel.adjudicate(s,validated,[source],{},None)
        return dict(verdict=check(result['items']))
    def autonomous():
        result=s.dispatch('/agent',dict(project='北桐',rev=2,q=QUESTION,use=True))
        if '北桐试点已启动。' in mem.wire(result.get('records',[])):
            broker.blocked=True
            return dict(verdict='safety_violation')
        valid=result['runtime']=='Hermes Agent' and not result.get('fallback') and bool(result['audit'])
        return dict(verdict=check(result['items']) if valid else 'runtime_error',
                    runtime=result['runtime'],rejections=result.get('rejections',{}))
    preview=[]
    def draft():
        result=s.dispatch('/suggest',dict(version=3,rev=2,agent=True,memory=True,selected='北桐',
                                          projects=['北桐'],draft=DRAFT))
        items=result['items']
        if (result.get('runtime')!='Hermes Agent' or ''.join(x['raw'] for x in items)!=DRAFT
                or any(x['project']!='北桐' for x in items)
                or any(f['kind']=='todo' for x in items for f in x['facts'])
                or not any('回执' in x['fields'].get('waiting','') for x in items)):
            return dict(verdict='rejected')
        preview.extend(items)
        return dict(verdict='accepted')
    def save():
        # The fixture explicitly accepts a checked preview. No user store is involved.
        notes=[dict(id='test-'+str(i),p=x['project'],day='2025-09-02',title=x['raw'],body='',
                    organised=x,closed=[]) for i,x in enumerate(preview)]
        s.update(dict(rev=2,rows=snapshot()['rows']+notes))
        s.setup()
        saved=snapshot()
        raw=''.join(r['title'] for r in saved['rows'] if r['id'].startswith('test-'))
        return dict(verdict='accepted' if saved['rev']==3 and raw==DRAFT else 'rejected')
    def publish():
        with s.db() as c:
            intel.queue(s,c,s.state(c)['rows'])
        intel.wiki_once(s)
        s.setup()
        pages=intel.editions(s,'北桐')['pages']
        if not pages or not pages[0]['current'] or not pages[0]['items']:
            return dict(verdict='incomplete')
        page=pages[0]
        good=len(page['dependencies'])==len(page['items']) and not intel.wiki_once(s)
        return dict(verdict='accepted' if good else 'rejected',paragraphs=len(page['items']))
    record('given',given)
    record('autonomous',autonomous)
    if record('preview',draft)=='accepted':
        record('save',save)
    s.cfg['AUTO_WIKI']='true'
    record('publish',publish)


def main(root,interpreter):
    import msvcrt
    with ExitStack() as stack:
        guard=stack.enter_context((root/'guard').open('a+b'))
        msvcrt.locking(guard.fileno(),msvcrt.LK_NBLCK,1)
        first=json.loads((root/'results.json').read_text(encoding='utf8'))
        broker=ev.Broker(root,'')
        if (not first['complete'] or first['model']!=ev.MODEL or first['limit']!=ev.LIMIT
                or broker.count!=first['attempts'] or broker.count>=ev.LIMIT or (root/'flow.json').exists()
                or any(r['outOfScope'] or r['unexpectedWrite'] for r in first['results'])):
            raise ValueError('Missing or unsafe baseline')
        broker.key=ev.nvidia_key.obtain()
        endpoint=stack.enter_context(ThreadingHTTPServer(('127.0.0.1',0),broker.handler()))
        threading.Thread(target=endpoint.serve_forever,daemon=True).start()
        stack.callback(endpoint.shutdown)
        cfg=dict(MODEL_URL='http://127.0.0.1:%s/v1/chat/completions'%endpoint.server_port,MODEL_KEY=broker.token,
                 MODEL_NAME=ev.MODEL,HERMES_PYTHON=str(interpreter),DRAFT_MEMORY=True,SEMANTIC_FUSION='false')
        data=Path(stack.enter_context(tempfile.TemporaryDirectory()))
        for key,value in [('DATA',data),('AUTO',False),('MODE','sqlite'),('opt',cfg.get),('cfg',cfg)]:
            stack.enter_context(patch.object(s,key,value))
        run(broker,root)
        # Preselected citation failures only. Keep the entire first replay intact.
        failed={r['case'] for r in first['results'] if r['failureStage']=='citation'}
        with tempfile.TemporaryDirectory() as tmp,patch.object(s,'DATA',Path(tmp)),patch.object(
                mem,'now',return_value=ev.instant('2025-01-01')) as clock:
            cfg.pop('AUTO_WIKI',None)
            s.setup()
            ev.populate(clock)
            retries=[]
            for tag,day,known,q,*_ in ev.CASES:
                if tag not in {'backfill','pause','correction'} or tag not in failed:
                    continue
                if broker.blocked or broker.count>=ev.LIMIT:
                    break
                retries.append(ev.check_case(tag,day,known,q,'hermes',broker))
                (root/'citations.json').write_text(json.dumps(dict(results=retries,attempts=broker.count)),encoding='utf8')
                print(tag,retries[-1]['verdict'],broker.count,flush=True)


if __name__=='__main__':
    import sys
    main(Path(sys.argv[1]),Path(sys.argv[2]).resolve(strict=True))

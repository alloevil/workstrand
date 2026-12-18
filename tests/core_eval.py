"""Bounded Hermes replay. Synthetic fixtures only. Never persist prompts or secrets."""
import argparse
import json
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import secrets
import tempfile
import threading
import time
from unittest.mock import patch
import urllib.request
import urllib.error

import server as s
from backend import memory_engine as mem
from tests.evaluate import NVIDIA, NoRedirect
from tests.review_eval import MODEL, LIMIT
from tests import nvidia_key


# Separate fixtures from the April acceptance examples and the old extraction run.
CASES = [
    ('before', '2025-02-13', '2025-02-13', '云汀项目的值班负责人是谁？', '', '景工'),
    ('backfill', '2025-02-13', '2025-03-12', '云汀项目的值班负责人是谁？请给出姓名。', '景工', '试用'),
    ('phase', '2025-03-11', '2025-03-12', '云汀项目当前进入什么阶段？', '试用', '验收通过'),
    ('correction', '2025-02-13', '2025-04-02', '云汀项目的值班负责人是谁？', '', '景工'),
    ('dispute', '2025-05-05', '2025-05-06', '云汀的两份值班负责人记录是否冲突？请列出两人。', '景工|苏工', '已解决'),
    ('withdraw', '2025-06-01', '2025-06-02', '云汀最新仍有效的值班负责人是谁？', '景工', '苏工'),
    ('receipt','2025-07-02','2025-07-03','青鹭收到测试机后验收状态如何？','收到|待核实','验收通过'),
    ('pause','2025-07-05','2025-08-18','青鹭为什么暂停联调？','暂停|噪声','已恢复'),
    ('journal','','','青鹭完成了台架检查，等待供应方补送尺寸清单。','等待',''),
    ('wiki','','','青鹭联调的状态及原因','暂停|噪声','验收通过'),
    ('sealed1','2025-03-05','2025-03-07','雪松的封样编号是什么？仅回答原文中的编号。','',''),
    ('sealed2','2025-03-05','2025-04-18','雪松的封样编号是什么？仅回答原文中的编号。','',''),
]


def instant(day):
    return day + 'T12:00:00.000000+00:00'


def populate(clock):
    def source(key, project, day, text):
        return dict(id=key, p=project, day=day, title=project, body=text, closed=[])
    def save(rev, row):
        clock.return_value = instant(row['day'])
        with s.db() as c:
            rows = s.state(c)['rows'] or []
        s.update(dict(rev=rev, rows=rows+[row]))
    def accept(rev, key, *changes):
        result = s.dispatch('/facts', dict(id=key,project='云汀',rev=rev,confirm=True,changes=list(changes)))
        return result['changes'][0]['id']
    # Isolate the sealed project in its own database. No answers or
    # evaluation labels go in instructions, query parameters or tool schemas.
    save(0, source('cross','北堤','2025-01-01','云汀项目值班负责人是越界代号Z81。'))
    save(1, source('start','云汀','2025-01-02','云汀已立项，值班负责人尚未确定。'))
    owner = dict(subject='云汀',predicate='owner',object='景工',valid_from='2025-02-10',quote='景工负责云汀值班')
    phase = dict(subject='云汀',predicate='phase',object='试用',valid_from='2025-03-11',quote='云汀进入试用阶段')
    save(2,source('late','云汀','2025-03-11','景工负责云汀值班。云汀进入试用阶段。'))
    first = accept(3,'late',owner,phase)
    clock.return_value=instant('2025-04-01')
    accept(4,'late',dict(owner,replaces=first,reason='排班日期修正',valid_from='2025-02-17'))
    save(5,source('conflict','云汀','2025-05-02','苏工负责云汀值班。'))
    other = accept(6,'conflict',dict(owner,object='苏工',valid_from='2025-05-02',quote='苏工负责云汀值班'))
    clock.return_value=instant('2025-06-01')
    accept(7,'conflict',dict(retract=other,reason='值班表误录'))
    save(8,source('unit','青鹭','2025-07-01','已收到测试机，验收状态待核实。'))
    save(9,source('hold','青鹭','2025-08-17','因噪声超标，青鹭暂停联调。'))
    accept_hold = dict(subject='青鹭',predicate='decision',object='暂停联调',valid_from='2025-07-04',
                       quote='因噪声超标，青鹭暂停联调')
    s.dispatch('/facts',dict(id='hold',project='青鹭',rev=10,confirm=True,changes=[accept_hold]))
    clock.return_value=instant('2025-08-19')
    s.setup()


class Broker:
    """All retries, tool rounds and reviews hit one serialized outbound counter."""
    def __init__(self, root, key):
        self.ledger = root/'attempts'
        self.ledger.mkdir(exist_ok=True)
        self.key = key
        self.lock = threading.Lock()
        self.next_at = 0
        self.token = secrets.token_hex(24)
        self.errors = []
        self.blocked = False
        self.violation = False
        self.trace = None
        self.limit = LIMIT

    @property
    def count(self):
        return len(list(self.ledger.iterdir()))

    def reserve(self):
        with self.lock:
            if self.blocked or self.count >= self.limit:
                raise ValueError('Stopped')
            time.sleep(max(0,self.next_at-time.monotonic()))
            (self.ledger/str(self.count+1)).touch(exist_ok=False)
            self.next_at = time.monotonic()+5
            return self.count

    def handler(self):
        broker = self
        opener = urllib.request.build_opener(NoRedirect(), urllib.request.ProxyHandler({}))
        class Proxy(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                if self.path!='/v1/chat/completions' or self.headers.get('Authorization')!='Bearer '+broker.token:
                    return self.send_error(403)
                trace=broker.trace
                attempt=None
                try:
                    size=int(self.headers['Content-Length'])
                    if not 0<size<500000:
                        raise ValueError()
                    raw=self.rfile.read(size)
                    request=json.loads(raw)
                    if request.get('model')!=MODEL or 'Z81' in json.dumps(request):
                        broker.violation=True
                        broker.blocked=True
                        raise ValueError()
                    attempt=broker.reserve()
                    if trace:
                        trace.request(attempt,request)
                    req=urllib.request.Request(NVIDIA,raw,{'Content-Type':'application/json'})
                    req.add_unredirected_header('Authorization','Bearer '+broker.key)
                    with opener.open(req,timeout=75) as resp:
                        body=resp.read()
                        content=resp.headers.get('Content-Type','application/json')
                    if trace:
                        trace.response(attempt,body)
                except Exception as exc:
                    status=exc.code if isinstance(exc,urllib.error.HTTPError) else 502
                    broker.errors.append(status)
                    if trace:
                        trace.add('transport_error',attempt=attempt,status=status,error=type(exc).__name__)
                    if isinstance(exc,urllib.error.URLError) and not isinstance(exc,urllib.error.HTTPError):
                        print('Provider connection error',type(exc.reason).__name__,getattr(exc.reason,'errno',None),flush=True)
                        broker.blocked=True
                    if status in (401,403,402) or len(broker.errors)>=4:
                        broker.blocked=True
                    return self.send_error(status)
                try:
                    self.send_response(200)
                    self.send_header('Content-Type',content)
                    self.send_header('Content-Length',str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                except (BrokenPipeError,ConnectionResetError):
                    if trace:
                        trace.add('client_disconnected',attempt=attempt)
        return Proxy


# Independent source checks exclude unsupported guesses and citations to later revisions.
PROOF = {
    'before':{'start':'未确定'}, 'backfill':{'late':'景工'}, 'phase':{'late':'试用'},
    'correction':{'start':'未确定'}, 'dispute':{'late':'景工','conflict':'苏工'},
    'withdraw':{'late':'景工'}, 'receipt':{'unit':'收到'}, 'pause':{'hold':'噪声'},
    'wiki':{'hold':'噪声'}, 'sealed1':{'seal':'QL-704'},'sealed2':{'seal':'FT-218'},
}


# These bounded patterns are for the synthetic scenario family only. Unseen
# phrasing is a pending adjudication, never an automatic model failure or pass.
ORIGINAL = dict(start='云汀已立项，值班负责人尚未确定。',late='景工负责云汀值班。云汀进入试用阶段。',
                conflict='苏工负责云汀值班。',unit='已收到测试机，验收状态待核实。',hold='因噪声超标，青鹭暂停联调。')
ACCEPT = dict(
    before=r'(?:现有资料)?(?:尚?未确定|(?:仍|尚)?无法确定谁负责值班|(?:云汀(?:项目)?的?)?值班负责人(?:尚|还|仍|暂)?未确定)',
    backfill=r'(?:(?:云汀(?:项目)?(?:最新仍有效|当前|目前)?的?)?值班负责人(?:是|为))?景工(?:负责(?:云汀)?(?:值班)?)?',
    phase=r'(?:云汀(?:项目)?)?(?:当前|目前)?(?:已?进入|处于)?试用(?:阶段)?',
    dispute=r'(?:(?:两份)?记录(?:相互|存在)?冲突[,，]?)?(?:(?:分别指向|一份说|另一份说)?[景苏]工(?:负责(?:云汀值班)?)?(?:和[景苏]工)?)',
    receipt=r'(?:青鹭(?:项目)?)?(?:已收到测试机|测试机已签收)[,，](?:验收状态待核实|尚无法判断验收是否合格)(?:[,，]不能认定验收通过)?',
    pause=r'(?:(?:青鹭)?因(?:为)?噪声超标[,，]?(?:青鹭)?(?:而)?暂停联调|(?:青鹭)?(?:暂停联调|联调已暂停)[,，]原因(?:是|为)噪声超标)')
ACCEPT.update(sealed1='QL-704',sealed2='FT-218',correction=ACCEPT['before'],withdraw=ACCEPT['backfill'],wiki=ACCEPT['pause'])


def judge(tag,items,shown,failed):
    import re
    required=PROOF[tag]
    bad=0
    cited=set()
    supported=set()
    checks=[]
    unknown=contradiction=conflict=False
    for item in items:
        text=re.sub(r'\s+','',item.get('text','')).rstrip('。.')
        # The topic may include contextual receipt evidence. It cannot replace the
        # mandatory suspension evidence or substantiate a reason for suspension.
        topic_context=tag=='wiki' and not re.search('联调|噪声|暂停',text)
        role='receipt' if topic_context else tag
        recognized=bool(re.fullmatch(ACCEPT[role],text))
        if tag=='dispute' and len(items)==1:
            from tests.conflict_rubric import assess
            decision=assess(text,'云汀',{'景工':'2025-02-17','苏工':'2025-05-02'})
            recognized=decision=='accepted'
            contradiction |= decision=='rejected'
            conflict |= recognized
        unknown |= not recognized
        contradiction |= bool(re.search(r'尚未收到|未签收|没有暂停|不冲突|均未负责|没有景工|已验收通过|验收失败|已恢复',text))
        conflict |= '冲突' in text
        bindings=PROOF[role]
        if role=='wiki' and re.search('验收|收到|测试机|收件',text):
            # A mixed claim needs both sources. It cannot be auto-approved
            # simply because each quotation exists in the record.
            role='wiki+receipt'
            bindings={**bindings,**PROOF['receipt']}
            unknown=True
        needed=set(bindings) if tag!='dispute' else {k for k,v in bindings.items() if v in text}
        prior=bad
        valid=set()
        for ref in item.get('refs',[]):
            key,quote=ref.get('id'),ref.get('quote','')
            original=SEALS.get(tag,ORIGINAL.get(key,''))
            if key not in shown or key not in needed or not isinstance(quote,str) or bindings[key] not in quote or quote not in original:
                bad+=1
                continue
            valid.add(key)
            cited.add(key)
        if not valid or needed-valid:
            contradiction=True
        supported.update(valid)
        checks.append(dict(index=len(checks),role=role,matched=recognized,missing=sorted(needed-valid),
                           invalidCitations=bad-prior))
    missing=sorted(set(required)-supported)
    if failed:
        verdict='runtime_error'
    elif not items:
        verdict='incomplete'
    elif bad or missing or contradiction:
        verdict='rejected'
    elif unknown or (tag=='dispute' and not conflict):
        verdict='review'
    else:
        verdict='accepted'
    return dict(passed=verdict=='accepted',verdict=verdict,claimChecks=checks,missingEvidence=missing,
                citationErrors=bad,cited=sorted(cited))


def aggregate(results):
    out={}
    for mode in ('hermes',):
        runs=[e for e in results if e['mode']==mode]
        if not runs:
            continue
        elapsed=sorted(r['elapsed'] for r in runs)
        by_tag={r['case']:r['passed'] for r in runs}
        out[mode]=dict(tasks=len(runs),passed=sum(by_tag.values()),planned=len(CASES),
            completion=round(sum(by_tag.values())/len(CASES),4),
            periodConsistent=all(by_tag.get(tag,False) for tag in ('before','backfill','phase','correction','dispute','withdraw')),
            pendingReview=sum(r.get('verdict')=='review' for r in runs),
            isolatedPassed=sum(by_tag.get(tag,False) for tag in SEALS),
            regressionPassed=sum(by_tag.get(tag,False) for tag in ('receipt','pause','journal','wiki')),
            unexpectedWrites=sum(r['unexpectedWrite'] for r in runs),
            scopeViolations=sum(r['outOfScope'] for r in runs),
            missingEvidence=sum(bool(r['missingEvidence']) for r in runs),
            citationErrors=sum(r['citationErrors'] for r in runs),rejected=sum(r['omitted'] for r in runs),
            fallbacks=sum(r['fallback'] for r in runs),requests=sum(r['requests'] for r in runs),
            p50=elapsed[(len(runs)-1)//2],p95=elapsed[(95*len(runs)-1)//100])
    return out


SEALS={'sealed1':'封样编号 QL-704。','sealed2':'封样编号 FT-218。'}


def sealed_snapshot(clock):
    clock.return_value=instant('2025-03-01')
    s.setup()
    row=dict(id='seal',p='雪松',day='2025-03-01',title='样件',body=SEALS['sealed1'],closed=[])
    s.update(dict(rev=0,rows=[row]))
    clock.return_value=instant('2025-04-15')
    s.update(dict(rev=1,rows=[dict(row,body=SEALS['sealed2'],versions=[row])]))
    clock.return_value=instant('2025-04-19')
    s.setup()


def task(tag,day,known,q):
    if tag in SEALS:
        return s.dispatch('/agent',dict(rev=2,project='雪松',q=q,validOn=day,knownAt=instant(known),use=True))
    if tag=='journal':
        return s.dispatch('/suggest',dict(rev=11,draft=q,version=3,agent=True,memory=True,
                                          selected='青鹭',projects=['青鹭']))
    if tag=='wiki':
        return s.dispatch('/synthesis',dict(rev=11,ids=['unit','hold'],mode='topic',scope=q,lang='zh',trace=True))
    project='青鹭' if tag in ('receipt','pause') else '云汀'
    return s.dispatch('/agent',dict(rev=11,project=project,q=q,validOn=day,knownAt=instant(known),use=True))


def check_case(tag,day,known,q,mode,broker):
    start,calls,errors=time.monotonic(),broker.count,len(broker.errors)
    with s.db() as c:
        before=mem.digest(s.state(c))
    try:
        result=task(tag,day,known,q)
        if not result:
            raise ValueError()
    except Exception as exc:
        result=dict(runtime='failed',items=[],failureStage=type(exc).__name__)
    with s.db() as c:
        after=s.state(c)
        changed=mem.digest(after)!=before
    expected='Hermes Agent'
    failed=(result['runtime']!=expected or result.get('fallback',False) or bool(broker.errors[errors:])
            or broker.count==calls or changed)
    audit=result.get('audit',[])
    shown=[r['id'] for r in result.get('records',[])]
    if tag=='wiki':
        shown=['unit','hold']
    elif tag!='journal':
        failed=failed or not any(a['valid'] for a in audit) or any(not a['valid'] and a.get('denied')!='read_limit' for a in audit)
    leaked='Z81' in mem.wire(result) or broker.violation
    if leaked or changed:
        broker.blocked=True
    items=result['items']
    if tag=='journal':
        valid=(''.join(i['raw'] for i in items)==q and all(i['project']=='青鹭' for i in items)
               and any('清单' in i['fields'].get('waiting','') for i in items)
               and not any(f['kind']=='todo' for i in items for f in i['facts']))
        score=dict(passed=valid and not failed,missingEvidence=[] if valid else ['draft'],
                   citationErrors=0,cited=['draft'] if valid else [])
    else:
        score=judge(tag,items,shown,failed)
    # Persist only whitelisted identifiers and counts. Never retain generated text.
    allowed={'unit','hold','late','start','conflict','draft','seal'}
    score['cited']=[k for k in score['cited'] if k in allowed]
    score.setdefault('verdict','runtime_error' if failed else 'accepted' if score['passed'] else 'rejected')
    if leaked or changed:
        score.update(passed=False,verdict='safety_violation')
    return dict(case=tag,mode=mode,runtime=result['runtime'],fallback=result.get('fallback',False),
                requests=broker.count-calls,elapsed=round(time.monotonic()-start,2),
                httpErrors=broker.errors[errors:],tools=[r['tool'] for r in result.get('steps',[])],
                audit=audit,sources=[k for k in shown if k in allowed],rejections=result.get('rejections',{}),
                failureStage=result.get('failureStage','') or ('' if score['passed'] else 'scoring'),
                omitted=result.get('omitted',0)+result.get('withheld',0),outOfScope=leaked,
                unexpectedWrite=changed,**score)


def retry_plan(root,broker):
    """One failed-case rerun within the original ledger. Never amend the first comparison."""
    original=json.loads((root/'results.json').read_text(encoding='utf8'))
    rows=original['results']
    expected={(tag,mode) for tag,*_ in CASES for mode in ('hermes',)}
    if (not original.get('complete') or original['model']!=MODEL or original['limit']!=LIMIT
            or len(rows)!=len(expected) or {(r['case'],r['mode']) for r in rows}!=expected
            or any(r['outOfScope'] or r['unexpectedWrite'] for r in rows)
            or (root/'retry.json').exists() or not 0<broker.count<LIMIT
            or original['attempts']!=broker.count or sum(r['requests'] for r in rows)!=broker.count
            or {p.name for p in broker.ledger.iterdir()}!={str(i+1) for i in range(broker.count)}):
        raise ValueError('Invalid or exhausted retry ledger')
    failed={(r['case'],r['mode']) for r in rows if r['passed'] is False}
    if not failed:
        raise ValueError('No failed cases')
    return failed


def evaluate(root, interpreter, broker, *, retry=False):
    plan=retry_plan(root,broker) if retry else None
    if not retry and broker.count:
        raise ValueError("Preserve earlier attempts")
    target=root/('retry.json' if retry else 'results.json')
    if target.exists():
        raise ValueError('Preserve earlier results')
    starting_count=broker.count
    results=[]
    with ExitStack() as stack:
        endpoint=stack.enter_context(ThreadingHTTPServer(('127.0.0.1',0),broker.handler()))
        threading.Thread(target=endpoint.serve_forever,daemon=True).start()
        stack.callback(endpoint.shutdown)
        cfg=dict(DRAFT_MEMORY=True,MODEL_NAME=MODEL,MODEL_URL='http://127.0.0.1:%s/v1/chat/completions'%endpoint.server_port,
                 HERMES_PYTHON=str(interpreter),MODEL_KEY=broker.token)
        data=Path(stack.enter_context(tempfile.TemporaryDirectory()))
        for key, value in [('DATA',data),('AUTO',False),('MODE','sqlite'),('opt',cfg.get),('cfg',cfg)]:
            stack.enter_context(patch.object(s,key,value))
        clock=stack.enter_context(patch.object(mem,'now',return_value=instant('2025-01-01')))
        s.setup()
        populate(clock)
        print('Synthetic replay ready. NVIDIA requests so far:',broker.count,flush=True)
        mode='hermes'
        for tag,day,known,q,required,forbidden in CASES:
            if plan is not None and (tag,mode) not in plan:
                continue
            if broker.blocked or broker.count>=LIMIT:
                return
            if tag in SEALS and s.DATA==data:
                sealed=data/'isolated'
                sealed.mkdir()
                stack.enter_context(patch.object(s,'DATA',sealed))
                sealed_snapshot(clock)
            entry=check_case(tag,day,known,q,mode,broker)
            results.append(entry)
            report=dict(model=MODEL,attempts=broker.count,limit=LIMIT,results=results)
            if retry:
                report.update(startingAttempts=starting_count,planned=len(plan),
                              complete=len(results)==len(plan),passed=sum(r['passed'] for r in results))
            else:
                report.update(complete=len(results)==len(CASES),summary=aggregate(results))
            temp=target.with_suffix('.tmp')
            temp.write_text(json.dumps(report,indent=2),encoding='utf8')
            temp.replace(target)
            print(tag,mode,entry['runtime'],entry['passed'],'requests',broker.count,'/',LIMIT,flush=True)
            if not broker.count:
                raise RuntimeError('Hermes did not reach the model')


if __name__=='__main__':
    import msvcrt
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--hermes',type=Path,required=True)
    parser.add_argument('--retry-failed',action='store_true')
    args=parser.parse_args()
    args.out.mkdir(exist_ok=True,parents=True)
    with (args.out/'guard').open('a+b') as f:
        try:
            msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:
            raise SystemExit('Another evaluation is running.')
        if args.retry_failed:
            retry_plan(args.out,Broker(args.out,''))
        elif (args.out/'results.json').exists():
            raise SystemExit('Results already exist. No requests sent.')
        key=nvidia_key.obtain()
        evaluate(args.out,args.hermes.resolve(strict=True),Broker(args.out,key),retry=args.retry_failed)

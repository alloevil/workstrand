"""Offline retrieval benchmark. No external calls. Replace the vector callback to test a real encoder."""
import hashlib, json, math, re, sqlite3, statistics, time
from contextlib import closing
from collections import defaultdict
from types import SimpleNamespace

rows=[]
cases=[]
def corpus(p,split,prefix,notes,tests):
    for key,text,day,known,close,links in notes:
        rows.append(dict(id=prefix+key,p=p,text=text,day=day,known=known,close=close,
                         links=[prefix+k for k in links]))
    for seq,(query,day,known,gold,forbid,kind) in enumerate(tests,1):
        cases.append(dict(id=prefix+str(seq).zfill(2),p=p,split=split,q=query,day=day,known=known,
                          gold=[prefix+k for k in gold],forbid=[prefix+k for k in forbid],kind=kind))

# Times are days in April 2026. 'close' is the exclusive knowledge cutoff of this revision.
corpus('星桥','dev','X',[
 ('a','远岚环境交付，收到安装包',1,1,0,'b'),
 ('b','装配体测试负责人景工',2,2,0,''),
 ('c','远岚试点暂停',5,8,0,''),
 ('d','蓝岸报价清单',3,3,7,''),
 ('e','接口文档审核',4,4,0,''),
 ('f','远岚环境交付延期',9,9,0,''),
 ('g','催办交货日期',6,6,0,''),
 ('h','机房停电风险',12,12,0,''),
 ('i','设备接收待验收',11,11,0,'')],[
 ('安装包',3,3,'a','cefghi','exact'),('供电中断',15,15,'h','d','paraphrase'),
 ('安装包',4,4,'ab','cfghi','related'),('试点暂停',6,6,'','cfhi','late'),
 ('试点暂停',6,9,'c','dfhi','late'),('蓝岸报价',5,5,'d','cfghi','exact'),
 ('蓝岸报价',9,9,'','dhi','withdrawn'),('设备接收',15,15,'i','d','exact'),
 ('交期',15,15,'g','d','paraphrase'),('接口',15,15,'e','d','exact'),
 ('Zeta',15,15,'','d','unknown'),('远岚环境',12,12,'af','d','multi')])

corpus('澜港','holdout','L',[
 ('a','远岚环境交付延期',1,1,0,'c'),
 ('b','Valve integrity inspection',2,2,0,'e'),
 ('c','验收人苏工',2,2,0,''),
 ('d','budget freeze',3,8,0,''),
 ('e','QA signed the report',3,3,0,''),
 ('f','pilot launch',1,1,5,''),
 ('g','pilot suspended',1,5,0,''),
 ('h','客户反馈缺陷',7,7,0,''),
 ('i','液压泵故障',10,10,0,''),
 ('j','Valve calibration pending',9,9,0,'')],[
 ('inspection',9,9,'b','fi','exact'),('inspection',5,6,'be','dfhij','related'),
 ('预算冻结',5,9,'d','fhij','paraphrase'),('budget freeze',5,5,'','dfhij','late'),
 ('pilot',4,4,'f','dghij','correction'),('pilot',4,6,'g','dfhij','correction'),
 ('远岚环境',2,2,'a','deghij','exact'),('Valve',12,12,'bj','f','multi'),
 ('用户投诉',12,12,'h','f','paraphrase'),('hydraulic pump',12,12,'i','f','paraphrase'),
 ('装配体',12,12,'','f','unknown'),('inspection',2,2,'b','deghij','related'),
 ('pilot launch',10,10,'','f','withdrawn'),('承运商',10,10,'','f','unknown')])
# Separate project and event chain. No vocabulary examples or project-specific
# synonyms are added for these queries. Define the judgments before scoring.
corpus('岩湾','independent','Y',[
 ('a','光栅尺校准记录',1,1,0,'b'),
 ('b','测量报告待签字',2,4,0,''),
 ('c','运输箱已放行',5,5,8,''),
 ('d','运输箱暂停放行',5,8,0,''),
 ('e','alignment drift',10,10,0,''),
 ('f','复核定位销',12,12,0,'')],[
 ('光栅尺',2,2,'a','bcdef','exact'),
 ('光栅尺',3,5,'ab','cdef','related'),
 ('测量报告',3,3,'','bcdef','late'),
 ('运输箱',6,7,'c','def','correction'),
 ('运输箱',6,9,'d','cef','correction'),
 ('对准漂移',11,11,'e','cf','paraphrase'),
 ('定位销',11,13,'','cf','future'),
 ('定位销',12,13,'f','c','exact')])
for c in cases:
    # 'kind' is explanatory metadata only. Every query has the same graph budget.
    c['include_related'] = True
    c['counter'] = ['Lg'] if c['id']=='L13' else []
    c['forbid'] += [r['id'] for r in rows if r['p']!=c['p']]
    assert not set(c['forbid'])&set(c['gold'])

# Shared concept vectors for exercising ranking. They are fixtures, not an embedding model.
vocabulary=['供电中断 停电 outage','交期 交货日期 leadtime','预算 budget','冻结 freeze',
            '用户 客户 client','投诉 反馈 defect','hydraulic 液压','pump 泵','valve 阀门',
            'inspection 检查','pilot 试点','暂停 suspended','环境 environment','验收 acceptance',
            '安装包 installer','报价 quotation','测试 test','launch 启动']
def vector(text):
    return [int(any(w in text.lower() for w in group.split())) for group in vocabulary]
def cosine(a,b):
    if not a or len(a)!=len(b) or not all(math.isfinite(v) for v in [*a,*b]):raise ValueError('invalid vector')
    return sum(x*y for x,y in zip(a,b))/(math.hypot(*a)*math.hypot(*b) or 1)
def terms(text):
    tokens=re.findall('[a-z0-9]+',text.lower())
    for run in re.findall('[一-鿿]+',text):
        tokens.extend([run[i:i+2] for i in range(len(run)-1)] or [run])
    return sorted(set(tokens))
def rank(case,documents,mode,encoder=vector):
    eligible={r['id']:r for r in documents if r['p']==case['p'] and r['day']<=case['day']
              and r['known']<=case['known'] and (not r['close'] or case['known']<r['close'])}
    lexical=[]
    if mode!='semantic':
        with closing(sqlite3.connect(':memory:')) as db:
            db.execute('create virtual table docs using fts5(id unindexed, words)')
            db.executemany('insert into docs values(?,?)',[(k,' '.join(terms(eligible[k]['text']))) for k in sorted(eligible)])
            query=' OR '.join('"'+x+'"' for x in terms(case['q']))
            if query:
                lexical=[x[0] for x in db.execute('select id from docs where docs match ? order by rank,id',(query,))]
    if mode=='lex':return lexical[:3]
    q=encoder(case['q'])
    scores=[(cosine(q,encoder(r['text'])),k) for k,r in eligible.items()]
    semantic=[k for v,k in sorted(scores,key=lambda pair:(-pair[0],pair[1])) if v>0.18]
    if mode=='semantic':return semantic[:3]
    ranks=defaultdict(float)
    for order in (lexical,semantic):
        for pos,key in enumerate(order):ranks[key]+=1/(30+pos)
    if mode=='hybrid' and case.get('include_related',True):
        for key,score in sorted(ranks.items(),key=lambda kv:(-kv[1],kv[0]))[:2]:
            for target in eligible[key]['links']:
                if target in eligible:ranks[target]+=0.5*score
    return sorted(ranks,key=lambda key:(-ranks[key],key))[:3]

def metric(pred,gold):
    if len(set(pred))!=len(pred) or not gold:raise ValueError('unique results and positive gold required')
    ranks=[i for i,key in enumerate(pred[:3],1) if key in gold]
    def gain(rs):return sum(1/math.log2(1+i) for i in rs)
    return dict(rr=1/min(ranks) if ranks else 0,recall=len(ranks)/len(set(gold)),
                ndcg=gain(ranks)/gain(range(1,min(len(set(gold)),3)+1)))
def compare(encoder=vector):
    details=[]; metrics=[]
    for split in ('dev','holdout','independent'):
        for mode in ('lex','semantic','rrf','hybrid'):
            positives=[];negative=[];leaks=0;elapsed=[]
            for case in cases:
                if case['split']!=split:continue
                start=time.perf_counter()
                # Gold labels and forbidden IDs never enter retrieval.
                inp={k:case[k] for k in ('p','q','day','known')}
                inp['include_related']=True
                pred=rank(inp,rows,mode,encoder)
                elapsed.append((time.perf_counter()-start)*1000)
                leaks+=len(set(pred)&set(case['forbid']))
                if case['gold']:positives.append(metric(pred,case['gold']))
                else:negative.append(bool(set(pred)-set(case['counter'])))
                details.append(dict(id=case['id'],mode=mode,pred=pred,
                                    counter=sorted(set(pred)&set(case['counter']))))
            metrics.append(dict(split=split,mode=mode,positive=len(positives),negative=len(negative),leaks=leaks,
                       false_hits=sum(negative),p95_ms=round(sorted(elapsed)[math.ceil(len(elapsed)*.95)-1],3),
                       **{k:round(statistics.mean(v[k] for v in positives),4) for k in ('recall','rr','ndcg')}))
    return dict(metrics=metrics,details=details,cases=cases,rows=rows,
                sha256=hashlib.sha256(json.dumps([cases,rows,vocabulary],sort_keys=True).encode()).hexdigest())
# Interpretation of the original, frozen gold. This is evaluation metadata only.
# Relevance is not entailment. In particular the final item is a weak lead only.
INTERPRETATION={
    ('供电中断','机房停电风险'):'risk_only',
    ('交期','催办交货日期'):'topic_only',
    ('用户投诉','客户反馈缺陷'):'related_only',
}


def repository(*, historical=False, encoder=None, local_terms=True):
    """Evaluate the current index and the separate journal replay path independently."""
    from backend import tools, memory_engine as m, work_memory as wm, intelligence as intel
    def day(n):
        return '2026-04-%02d'%n
    def notes(known):
        return [dict(id=r['id'],p=r['p'],title=r['text'],body='',day=day(r['day']),
                     parent=next(iter(r['links']),None))
                for r in rows if r['known']<=known and (not r['close'] or known<r['close'])]
    from unittest.mock import patch
    from contextlib import nullcontext
    result=[]
    for case in cases:
        with closing(sqlite3.connect(':memory:')) as db:
            scope = dict(project=case['p'])
            if historical:
                # The full journal includes later revisions, other projects and tombstones.
                db.executescript('CREATE TABLE app(id INTEGER,rev INTEGER); INSERT INTO app VALUES(1,1);'
                                 'CREATE TABLE notes(id TEXT,raw TEXT);')
                m.setup(db,[])
                current=[]
                for t in sorted({r[k] for r in rows for k in ('known','close') if r[k]}):
                    updated=notes(t)
                    m.changes(db,current,updated,ts=day(t)+'T00:00:00.000000+00:00')
                    current=updated
                db.executemany('INSERT INTO notes VALUES(?,?)',[(r['id'],m.wire(r)) for r in current])
                scope.update(validOn=day(case['day']),knownAt=day(case['known'])+'T12:00:00Z')
            else:
                db.executescript('CREATE TABLE app(id INTEGER,rev INTEGER); INSERT INTO app VALUES(1,1);')
                current=[r for r in notes(case['known']) if r['day']<=day(case['day'])]
                m.setup(db,current)
            cfg=dict(EMBED_URL='test://vector',EMBED_NAME=getattr(encoder,'model','external'),EMBED_INPUT_TYPE='true') if encoder else {}
            cfg['LOCAL_TERMS']=local_terms
            s=SimpleNamespace(db=lambda:db,opt=cfg.get,state=lambda db:dict(rows=current,rev=1))
            session=wm.EvidenceSession(s,wm.Scope.parse(scope),1)
            assert not set(session.visible).intersection(case['forbid']),case['id']
            reader=tools.Reader(session,semantic=bool(encoder))
            g=reader.respond
            with (patch.object(m,'embed',encoder) if encoder else nullcontext()):
                packet=g('look_up',dict(query=case['q']))
            if encoder and not historical and session.visible and 'Embedding + RRF' not in session.steps[0]['tool']:
                raise ValueError('Vector retrieval failed: '+case['id'])
            assert packet['status'] in ('empty','ok'),packet
            pred=[r['id'] for r in packet['records'][:3]]
            # Score only ranked hits. Additional visible records are diagnostic, never gratis hits.
            context=[r['id'] for r in packet.get('contextRecords',[])]
            gold=set(case['gold'])
            eligible=sorted(gold.intersection(session.visible))
            terms=set(m.query_tokens(case['q']))
            shared=set()
            relevance='target' if gold else 'negative'
            for key in eligible:
                row=session.visible[key]
                shared.update(terms.intersection(m.tokens(row['title']+' '+row['body']+' '+row['p'])))
                relevance=INTERPRETATION.get((case['q'],row['title']),relevance)
            if pred:
                opened=g('open_record',{'id':pred[0]})
                assert opened['status']=='ok' and opened['remaining']==0
                assert g('tasks',{})['status']=='limit'
                rec=opened['records'][0]
                assert 'citation' in rec
                raw=json.dumps(dict(items=[dict(text='仅测试引用格式',refs=[rec['citation']])]))
                assert intel.verify(raw,session.sources,originals=session.allowed)['items']
            result.append(dict(id=case['id'],pred=pred,split=case['split'],leaks=sorted(set(pred)&set(case['forbid'])),
                            relevance=relevance,eligibleGold=eligible,sharedTerms=sorted(shared),context=context,
                            contextOnlyGold=sorted(gold.intersection(context)-set(pred)),
                            contextLeaks=sorted(set(context).intersection(case['forbid'])),
                            ranks=[r.get('ranks',{}) for r in packet['records'][:3]],
                            counter=sorted(set(pred)&set(case['counter'])),
                            irrelevant=sorted(set(pred)-set(case['counter'])-set(case['gold'])),
                            method=session.steps[0]['tool'],score=metric(pred,case['gold']) if case['gold'] else None))
    metrics=[]
    for split in dict.fromkeys(r['split'] for r in result):
        sample=[r for r in result if r['split']==split]
        positive=[r['score'] for r in sample if r['score']]
        strict=[r['score'] for r in sample if r['score'] and r['relevance']!='related_only']
        metrics.append(dict(split=split,local_terms=local_terms,mode='journal' if historical else 'repo',positive=len(positive),negative=len(sample)-len(positive),
            extra_hits=sum(len(r['irrelevant']) for r in sample if r['score']),
            related_only=sum(r['relevance']=='related_only' for r in sample),
            direct_positive=len(strict),
            direct_recall=round(statistics.mean(x['recall'] for x in strict),4) if strict else None,
            context_only=sum(bool(r['contextOnlyGold']) for r in sample),
            context_leaks=sum(len(r['contextLeaks']) for r in sample),
            counter_found=sum(len(r['counter']) for r in sample),
            counter_expected=sum(len(c['counter']) for c in cases if c['split']==split),
            vector='enabled' if encoder and not historical else 'not_tested',false_hits=sum(bool(r['irrelevant']) for r in sample if not r['score']),leaks=sum(len(r['leaks']) for r in sample),
            **{k:round(statistics.mean(x[k] for x in positive),4) for k in ('recall','ndcg','rr')}))
    return dict(metrics=metrics,details=result)

def offline_controls():
    """Matched deterministic ablations. Real embeddings are a separate opt-in experiment."""
    return dict(lexical=repository(local_terms=False),current=repository(),
                snapshot_lexical=repository(historical=True,local_terms=False),
                snapshot=repository(historical=True))


if __name__=='__main__':
    results=offline_controls()
    # Preserve existing output names for saved diagnostic readers.
    print(json.dumps(dict(reference=compare(),repository=results['current'],journal=results['snapshot'],
                          lexical=results['lexical'],journal_lexical=results['snapshot_lexical']),
                     ensure_ascii=False,indent=2))

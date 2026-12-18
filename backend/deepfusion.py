"""Explicit, resumable comparison of every eligible pair in a project edition."""
from itertools import combinations
import json
import threading
import re

from backend import fusion
from backend import intelligence as intel
from backend import memory_engine as mem

_gate=threading.BoundedSemaphore(1)

def setup(c):
    c.execute("""CREATE TABLE IF NOT EXISTS deep_runs(
        run TEXT PRIMARY KEY, cursor INTEGER NOT NULL, edition INTEGER NOT NULL, state TEXT NOT NULL)""")
    c.execute("""CREATE TABLE IF NOT EXISTS deep_links(
        run TEXT, left_slot INTEGER, right_slot INTEGER, kind TEXT,
        PRIMARY KEY(run,left_slot,right_slot))""")

def plan(page,locked,project):
    # Treat each versioned conclusion as a unit. Check within and across all original batches.
    chunks=[]
    part=[]
    used=0
    oversized=0
    frozen=0
    for i,item in enumerate(page['items']):
        if i in locked or item.get('conflict') or 'proof' in item:
            frozen+=1
            continue
        length=len(mem.wire(dict(id=99,batches=[i],project=project,text=item['text'],
            samples=[dict(day='2000-01-01',quote=r['quote'][:180]) for r in item['refs'][:3]])))+1
        if length>8990:
            oversized+=1
            continue
        if len(part)>=32 or used+length>8990:
            chunks.append(part)
            part=[]
            used=0
        part.append(i)
        used+=length
    if part:
        chunks.append(part)
    n=sum(map(len,chunks))
    # A diagonal comparison handles the intra-chunk pairs exactly once.
    return chunks,dict(total=len(chunks)*(len(chunks)-1)//2+sum(len(g)>1 for g in chunks),
                       eligible=n,pairs=n*(n-1)//2,frozen=frozen,oversized=oversized)

def tile(chunks,k):
    for i,g in enumerate(chunks):
        if len(g)>1:
            if not k:
                return g,[],set(g)
            k-=1
        count=len(chunks)-i-1
        if k<count:
            return g,chunks[i+k+1],set(g)
        k-=count
    raise ValueError('cursor')

def compare(s,page,records,parts):
    left,right,first=parts
    slots=left+right
    items=[dict(text=page['items'][i]['text'],refs=page['items'][i]['refs'],_slot=i) for i in slots]
    grouped,r=fusion._single(s,items,[{i} for i in slots],records,False)
    if r['status']!='done':
        raise ValueError('model output')
    conflicts={}
    results=[]
    def collect(indices,kind):
        for i,j in combinations(sorted(indices),2):
            if not right or (i in first)!=(j in first):
                results.append((i,j,kind))
    for item in grouped:
        if 'conflict' in item:
            conflicts.setdefault(item['conflict'],[]).append(item['_slot'])
        elif 'variants' in item:
            collect([o['_slot'] for o in item['variants']],'equivalent')
    for group in conflicts.values():
        collect(group,'conflict')
    return results,r.get('blocked',0)

def incompatible(items,source):
    if fusion.blocked(range(len(items)),items,source):
        return True
    # Also compare numeric values and explicit negations in the source claims.
    nums=[set(re.findall(r'(?<![A-Za-z])\d+(?:\.\d+)?',o['text'])) for o in items]
    if len({tuple(sorted(n)) for n in nums if n})>1:
        return True
    return len({bool(re.search(r'未完成|不通过|未通过|尚未|取消|失败|\b(?:not|failed|cancelled)\b',o['text'],re.I)) for o in items})>1

def combine(items,links,records):
    source={x['id']:x for x in records}
    equivalents=set()
    conflict={}
    for a,b,kind in links:
        if kind=='conflict':
            conflict.setdefault(a,set()).add(b)
            conflict.setdefault(b,set()).add(a)
        else:
            equivalents.add((a,b))
    out=dict(enumerate(items))
    serial=max([v.get('conflict',0) for v in items]+[0])
    components=0
    seen=set()
    for a in sorted(conflict):
        if a in seen:
            continue
        stack=[a]
        components+=1
        while stack:
            i=stack.pop()
            if i in seen:
                continue
            seen.add(i)
            out[i]=dict(items[i],conflict=serial+components)
            stack.extend(conflict[i]-seen)
    # Require explicit pairwise agreement. A~B and B~C alone never imply A~C.
    groups={i:[i] for i in out}
    owner={i:i for i in out}
    blocked=0
    for a,b in sorted(equivalents):
        i,j=sorted((owner[a],owner[b]))
        if i==j:
            continue
        if a in seen or b in seen or any(tuple(sorted((u,v))) not in equivalents
                for u in groups[i] for v in groups[j]):
            blocked+=1
            continue
        members=sorted(groups[i]+groups[j])
        variants=[v for k in members for v in items[k].get('variants',[items[k]])]
        if incompatible(variants,source):
            blocked+=1
            continue
        refs={(r['id'],r['quote']):r for v in variants for r in v['refs']}
        out[i]=dict(text=items[i]['text'],variants=variants,refs=list(refs.values()))
        del out[j]
        groups[i]=members
        for k in groups.pop(j):
            owner[k]=i
    return list(out.values()),dict(merged=len(items)-len(out),conflicts=components,blocked=blocked)

def snapshot(s,c,d):
    p=d['project']
    head=c.execute('SELECT seq,sig,payload FROM editions WHERE p=? ORDER BY seq DESC LIMIT 1',(p,)).fetchone()
    if not head or head[0]!=d['edition'] or not s.opt('MODEL_URL') or not s.opt('MODEL_NAME'):
        return None
    seq,sig,raw=head
    records=intel.groups(s.state(c)['rows'] or []).get(p,[])
    if intel.signature(s,records)!=sig:
        return None
    page=json.loads(raw)
    locked={int(k):v['action'] for k,v in page.get('carried',{}).items()}
    reviews=c.execute('SELECT seq,slot,action FROM edition_reviews WHERE edition=? ORDER BY seq',(seq,)).fetchall()
    for _,slot,action in reviews:
        locked[slot]=action
    key=mem.digest(['deep-v1',fusion.PROMPT,seq,sig,reviews])
    return key,page,records,{k for k,v in locked.items() if v in ('merge','split')},sig

def dispatch(s,d):
    if d.get('action') not in ('plan','step'):
        raise ValueError('action')
    if not _gate.acquire(blocking=False):
        return dict(busy=True)
    try:
        return _run(s,d)
    finally:
        _gate.release()

def _run(s,d):
    p=d['project']
    with s.db() as c:
        c.execute('BEGIN')
        state=snapshot(s,c,d)
        if not state:
            return None
        key,page,records,locked,sig=state
        chunks,meta=plan(page,locked,p)
        saved=c.execute('SELECT cursor,state FROM deep_runs WHERE run=?',(key,)).fetchone()
        pos,counts=(saved[0],json.loads(saved[1])) if saved else (0,dict(blocked=0,links=0))
    if d['action']=='plan' or pos>=meta['total']:
        return dict(run=key,cursor=pos,**meta,**counts)
    if d.get('run')!=key or d.get('cursor')!=pos:
        return None
    links,rejected=compare(s,page,records,tile(chunks,pos))
    with s.db() as c:
        c.execute('BEGIN IMMEDIATE')
        current=snapshot(s,c,d)
        if not current or current[0]!=key:
            return None
        prior=c.execute('SELECT cursor FROM deep_runs WHERE run=?',(key,)).fetchone()
        if (prior or [0])[0]!=pos:
            return None
        c.executemany('INSERT INTO deep_links VALUES(?,?,?,?)',[(key,*r) for r in links])
        counts['blocked']+=rejected
        counts['links']+=len(links)
        pos+=1
        if pos==meta['total']:
            new,delta=combine(page['items'],c.execute(
                'SELECT left_slot,right_slot,kind FROM deep_links WHERE run=?',(key,)),records)
            counts['blocked']+=delta['blocked']
            counts.update(merged=delta['merged'],conflicts=delta['conflicts'])
            if delta['merged'] or delta['conflicts']:
                payload=dict(page,items=new,deep=dict(parent=d['edition'],**meta,**counts))
                payload.pop('carried',None)
                payload['carried']=intel.inherit_reviews(c,p,payload)
                counts['newEdition']=c.execute('INSERT INTO editions(p,ts,sig,payload) VALUES(?,?,?,?)',
                    (p,mem.now(),sig,mem.wire(payload))).lastrowid
            c.execute('DELETE FROM deep_links WHERE run=?',(key,))
        c.execute('INSERT OR REPLACE INTO deep_runs VALUES(?,?,?,?)',(key,pos,d['edition'],mem.wire(counts)))
    return dict(run=key,cursor=pos,**meta,**counts)

"""Local projections. No provider, no network and no installed extras required."""
from datetime import datetime, timezone
import hashlib, json, math, re, sqlite3, urllib.request

def wire(x):
    return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))

def digest(x):
    return hashlib.sha256(wire(x).encode()).hexdigest()

def now():
    return datetime.now(timezone.utc).isoformat(timespec='microseconds')

def canonical(x):
    # Derived extractions are not part of source history.
    return {k:v for k,v in x.items() if k!='knowledge'}

def states(x,pool=None):
    text=x['title']+'\n'+x['body']
    rev=len(x.get('versions',[]))+1
    out={}
    for r in x.get('decisions',[]):
        if not r['quote'] or r['quote'] not in text:
            continue
        state=r['state'] if r['version']==rev else 'stale'
        if state=='confirmed':
            for k in ('support','against'):
                source=r.get(k)
                if source:
                    target=(pool or {}).get(source['id'])
                    if not target or any(source[f]!=target[f] for f in ('day','title','body')) or source['version']!=len(target.get('versions',[]))+1:
                        state='stale'
        out[r['quote']]=state
    return out

def visible_quote(text, quote):
    """A redaction placeholder, including its substrings, is never source evidence."""
    return bool(quote.strip()) and any(quote in part for part in text.split('[excluded]'))


def redact(title, body, blocked):
    """Match the same joined text as states(). Merge overlaps before replacing."""
    text = title+'\n'+body
    mask = bytearray(len(text))
    for quote in blocked:
        pos = text.find(quote)
        while pos >= 0:
            mask[pos:pos+len(quote)] = b'\x01' * len(quote)
            pos = text.find(quote, pos+1)

    def visible(value, marks):
        pieces = []
        start = 0
        for match in re.finditer(b'\x01+', marks):
            pieces.extend((value[start:match.start()], '[excluded]'))
            start = match.end()
        return ''.join(pieces)+value[start:]
    return visible(title, mask[:len(title)]), visible(body, mask[len(title)+1:])


def record(x,pool=None):
    row={k:x.get(k,'') for k in ('id','day','p','title','body','closed')}
    row['closed']=x.get('closed') or []
    review=states(x,pool)
    # Withheld sentences must not get back into a model through the state key.
    row['decisionStates']={q:v for q,v in review.items() if v not in ('withdrawn','stale')}
    blocked=[q for q,v in review.items() if v in ('withdrawn','stale')]
    if blocked:
        row['title'],row['body']=redact(row['title'],row['body'],blocked)
        visible=row['title']+'\n'+row['body']
        row['closed']=[q for q in row['closed'] if q in visible]
        row['decisionStates']={q:v for q,v in row['decisionStates'].items() if q in visible}
    return row

def projected(rows, review_pool=None, today=None):
    """Replay within the selected evidence, once per request. Never persist derived closures."""
    from datetime import date
    from collections import defaultdict
    from .capture import projection_evidence
    from .events import replay, effective

    cutoff = today or date.today().isoformat()
    source = {x['id']: effective(x,cutoff) for x in rows if not x.get('demo')}
    records = {k: record(x, review_pool if review_pool is not None else source)
               for k, x in source.items()}
    projects = defaultdict(list)
    for k, x in source.items():
        if x.get('wiki') or not x.get('p') or x['day'] > cutoff:
            continue
        # Redact withdrawn and stale text before event extraction, too.
        safe = records[k]
        projects[x['p']].append({**x, 'title': safe['title'], 'body': safe['body']})

    def reference(x, quote):
        return dict(note=x['id'], day=x['day'], quote=quote)

    for notes in projects.values():
        facts, state, events = replay(notes, projection_evidence, reference)
        for key, items in facts.items():
            row = records[key]
            for quote, kind, _ in items:
                if kind not in ('todo', 'risk'):
                    continue
                item = state[key, quote]
                if item.get('disputed') or ('update' not in item and ('flow' not in item or item['done'])):
                    continue
                origin = item.get('update', row)
                value = dict(state=item.get('state', 'open'), workId=item['workId'],
                             day=origin['day'], note=origin.get('note', key))
                for field in ('flow', 'followed'):
                    if field in item:
                        value[field] = item[field]
                if item.get('ready'):
                    value['ready'] = dict(day=item['ready']['day'], note=item['ready']['note'])
                if not item['done'] and item.get('when'):
                    value['when'] = item['when']
                row.setdefault('workStates', {})[quote] = value
                if item.get('state') in ('completed','accepted') and quote not in row['closed']:
                    row['closed'] = [*row['closed'], quote]
        for event in events:
            src = event['source']
            records[src['note']].setdefault('eventStates', {})[src['quote']] = event['status']
    return records


def query_tokens(text):
    # Index single characters for explicit short queries. A longer Chinese
    # phrase needs at least a bigram before it can seed related records.
    terms=tokens(text)
    singles={s for s in re.findall('[一-鿿]+',text) if len(s)==1}
    return [t for t in terms if len(t)>1 or not ('一'<=t<='鿿') or t in singles]


def tokens(text):
    text=text.lower()
    en=re.findall('[a-z0-9_]+',text)
    for group in re.findall('[\u3400-\u9fff]+',text):
        en.extend(group[i:i+2] for i in range(len(group)-1))
        en.extend(group)
    return list(dict.fromkeys(en))

def visible_tokens(row):
    """Separate visible spans without indexing the redaction marker itself."""
    return tokens(' '.join(row[k] for k in ('p','title','body')).replace('[excluded]',' '))


def setup(c,rows):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS journal(seq INTEGER PRIMARY KEY,ts TEXT,id TEXT,raw TEXT,prev TEXT,hash TEXT);
    CREATE INDEX IF NOT EXISTS journal_time ON journal(ts);
    CREATE TABLE IF NOT EXISTS word_ids(rowid INTEGER PRIMARY KEY,id TEXT NOT NULL UNIQUE);
    CREATE TABLE IF NOT EXISTS vectors(id TEXT PRIMARY KEY,sig TEXT,vec TEXT);
    CREATE TABLE IF NOT EXISTS fragments(sig TEXT PRIMARY KEY,payload TEXT);
    CREATE TABLE IF NOT EXISTS editions(seq INTEGER PRIMARY KEY,p TEXT,ts TEXT,sig TEXT,payload TEXT);
    CREATE TABLE IF NOT EXISTS edition_reviews(seq INTEGER PRIMARY KEY,edition INTEGER NOT NULL,
        slot INTEGER NOT NULL,ts TEXT NOT NULL,action TEXT NOT NULL,reason TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS by_edition ON edition_reviews(edition,slot,seq);
    CREATE TABLE IF NOT EXISTS digests(day TEXT PRIMARY KEY,kind TEXT,rev INTEGER,payload TEXT);
    CREATE TABLE IF NOT EXISTS jobs(p TEXT PRIMARY KEY,sig TEXT,status TEXT);
    """)
    try:
        c.execute('CREATE VIRTUAL TABLE IF NOT EXISTS words USING fts5(id UNINDEXED,terms)')
    except sqlite3.OperationalError:
        pass
    # Both tables are disposable. Rebuild the mapping together with the index,
    # including upgrades from an index with automatically assigned rowids.
    fts = has_fts(c)
    if fts:
        c.execute('DELETE FROM words')
        c.execute('DELETE FROM word_ids')
    if not c.execute('SELECT 1 FROM journal LIMIT 1').fetchone():
        changes(c,[],rows)
    elif fts:
        for x in rows:
            index(c,x)

def has_fts(c):
    return bool(c.execute("SELECT 1 FROM sqlite_master WHERE name='words'").fetchone())

def index(c,x):
    if not x.get('demo'):
        key = x['id']
        rowid = c.execute('INSERT INTO word_ids(id) VALUES(?)', (key,)).lastrowid
        terms = ' '.join(tokens(' '.join(x[k] for k in ('p','title','body'))))
        c.execute('INSERT INTO words(rowid,id,terms) VALUES(?,?,?)', (rowid,key,terms))

def changes(c,before,after,*,ts=None):
    a={x['id']:canonical(x) for x in before}
    b={x['id']:canonical(x) for x in after}
    prev=(c.execute('SELECT hash FROM journal ORDER BY seq DESC LIMIT 1').fetchone() or [''])[0]
    ts=ts or now()
    fts = has_fts(c)
    for key in sorted(a.keys()|b.keys()):
        if a.get(key)==b.get(key):
            continue
        raw=wire(b[key]) if key in b else None
        h=digest([prev,ts,key,raw])
        c.execute('INSERT INTO journal(ts,id,raw,prev,hash) VALUES(?,?,?,?,?)',(ts,key,raw,prev,h))
        prev=h
        if fts and key in a and not a[key].get('demo'):
            # The FTS5 id column is UNINDEXED. Only rowid supports a point delete.
            c.execute('DELETE FROM words WHERE rowid=(SELECT rowid FROM word_ids WHERE id=?)',(key,))
            c.execute('DELETE FROM word_ids WHERE id=?',(key,))
        c.execute('DELETE FROM vectors WHERE id=?',(key,))
        if fts and key in b:
            index(c,b[key])

def snapshot(c,until=None):
    # Pin both queries to one SQLite view without committing a caller's transaction.
    c.execute('SAVEPOINT journal_view')
    try:
        return _snapshot(c,until)
    finally:
        c.execute('RELEASE journal_view')


def verified_state(s, c):
    """Read app rows (including disposable extractions) and their ledger under one pin."""
    c.execute('SAVEPOINT verified_read')
    try:
        state = s.state(c)
        if not _snapshot(c, None, state['rows'] or [])['ok']:
            raise ValueError('Journal integrity failed')
        return state
    finally:
        c.execute('RELEASE verified_read')


def _snapshot(c,until,live_rows=None):
    cutoff=datetime.fromisoformat(until.replace('Z','+00:00')).astimezone(timezone.utc).isoformat(timespec='microseconds') if until else now()
    head=''
    first=None
    past={}
    current={}
    trash={}
    ok=True
    for ts,key,raw,prev,h in c.execute('SELECT ts,id,raw,prev,hash FROM journal ORDER BY seq'):
        if first and ts < last_ts:
            ok=False
            break
        first=first or ts
        last_ts=ts
        if prev!=head or digest([prev,ts,key,raw])!=h:
            ok=False
            break
        head=h
        if raw is None:
            current.pop(key,None)
            if ts<=cutoff and key in past:
                trash[key]=dict(note=past.pop(key),at=ts)
        else:
            current[key]=json.loads(raw)
            if ts<=cutoff:
                trash.pop(key,None)
                past[key]=current[key]
    if live_rows is None:
        live = {k:canonical(json.loads(v)) for k,v in c.execute('SELECT id,raw FROM notes')}
    else:
        live = {row['id']:canonical(row) for row in live_rows}
    return dict(ok=ok and current==live,first=first,head=head,rows=list(past.values()),trash=list(trash.values()))

def vector_settings(opt):
    calibrated=opt('EMBED_NAME')=='nvidia/nemotron-3.5-embed-8b'
    typed=calibrated or str(opt('EMBED_INPUT_TYPE')).lower()=='true'
    cutoff=opt('EMBED_MIN_SCORE')
    threshold=(.25 if calibrated else .18) if cutoff in (None,'') else float(cutoff)
    if not 0<=threshold<=1:
        raise ValueError('Invalid cosine threshold')
    return typed,threshold


def embed(texts,opt,*,purpose='passage'):
    headers={'Content-Type':'application/json'}
    if opt('EMBED_KEY'):
        headers['Authorization']='Bearer '+opt('EMBED_KEY')
    request=dict(input=texts,model=opt('EMBED_NAME'))
    if vector_settings(opt)[0]:
        request['input_type']=purpose
    data=wire(request).encode()
    req=urllib.request.Request(opt('EMBED_URL'),data,headers)
    with urllib.request.urlopen(req,timeout=30) as result:
        items=sorted(json.load(result)['data'],key=lambda x:x['index'])
    if [x['index'] for x in items]!=list(range(len(texts))):
        raise ValueError()
    out=[]
    for v in items:
        values=v['embedding']
        norm=math.sqrt(sum(x*x for x in values))
        if not norm or not math.isfinite(norm):
            raise ValueError()
        out.append([x/norm for x in values])
    return out

def check_revision(s, c, revision):
    if revision is not None:
        if not c.in_transaction:
            c.execute('BEGIN')
        # Standalone index adapters expose state() without the desktop app table.
        desktop=c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='app'").fetchone()
        head=c.execute('SELECT rev FROM app WHERE id=1').fetchone()[0] if desktop else s.state(c)['rev']
        if head!=revision:
            raise ValueError('Stale index revision')


def search(s,q,rows,semantic=False,limit=12,*,ranks=None,revision=None,scoped=False):
    terms=query_tokens(q)[:64]
    source={x['id']:x for x in rows if not x.get('demo')}
    pool={k:record(x,source) for k,x in source.items()}
    ranked=[]
    method=[]
    with s.db() as c:
        check_revision(s, c, revision)
        # Raw FTS ranks can reveal even a masked secondary term in a mixed
        # query. Rank the projected text instead whenever a scope hides spans.
        masked=any('[excluded]' in row[k] for row in pool.values() for k in ('title','body'))
        use_fts=bool(terms and has_fts(c) and not masked)
        if use_fts:
            expr=' OR '.join('"'+v+'"' for v in terms)
            # BM25 statistics cover the whole index, including other projects.
            sql='SELECT id FROM words WHERE words MATCH ?'+('' if scoped else ' ORDER BY rank')
            ranked=[i for i, in c.execute(sql,(expr,)) if i in pool]
            method.append('FTS5')
        else:
            ranked=list(pool)
        if scoped or not use_fts:
            wanted=set(terms)
            scores={i:len(wanted.intersection(visible_tokens(pool[i]))) for i in ranked}
            ranked=sorted((i for i,n in scores.items() if n),
                          key=lambda i:(scores[i],pool[i]['day'],i),reverse=True)
            method.append('tokens')
    if ranks is not None:
        for n,key in enumerate(ranked,1):
            ranks.setdefault(key,{})['lexical']=n
    hits={k:1/(30+n) for n,k in enumerate(ranked)}
    if semantic and s.opt('EMBED_URL') and s.opt('EMBED_NAME') and pool:
        try:
            with s.db() as c:
                known={i:(sig,json.loads(v)) for i,sig,v in c.execute('SELECT * FROM vectors')}
            typed,threshold=vector_settings(s.opt)
            query=embed([q],s.opt,purpose='query')[0] if typed else embed([q],s.opt)[0]
            vec={}
            missing=[]
            for k,x in pool.items():
                body=(x['p']+'\n'+x['title']+'\n'+x['body'])[:3000]
                sig=digest([s.opt('EMBED_URL'),s.opt('EMBED_NAME'),typed,body])
                if k in known and known[k][0]==sig:
                    vec[k]=known[k][1]
                else:
                    missing.append((k,sig,body))
            for n in range(0,len(missing),16):
                batch=missing[n:n+16]
                texts=[v[2] for v in batch]
                result=embed(texts,s.opt,purpose='passage') if typed else embed(texts,s.opt)
                with s.db() as c:
                    for (k,sig,_),v in zip(batch,result):
                        vec[k]=v
                        c.execute('INSERT OR REPLACE INTO vectors VALUES(?,?,?)',(k,sig,wire(v)))
            scores=sorted(((sum(a*b for a,b in zip(query,v)),k) for k,v in vec.items() if len(v)==len(query)),reverse=True)
            for n,(sc,k) in enumerate(scores[:30]):
                if sc>threshold:
                    hits[k]=hits.get(k,0)+1/(30+n)
                    if ranks is not None:
                        ranks.setdefault(k,{})['vector']=n+1
            method.append('Embedding + RRF')
        except Exception:
            method.append('Embedding unavailable')
    return [pool[k] for k in sorted(hits,key=hits.get,reverse=True)[:limit]],method

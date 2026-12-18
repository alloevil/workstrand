"""D08. Offline adjudication. Never use the answer model's verdict as an acceptance label."""
from collections import Counter
import unicodedata


def content_chain(case):
    """Compare ordered event text, ignoring reassigned IDs and project display names."""
    def normalize(text):
        return ''.join(unicodedata.normalize('NFKC',text).casefold().split())
    project=normalize(case['project'])
    return tuple(normalize(r.get('body') or r.get('title','')).replace(project,'{project}')
                 for r in case['records'])


def check_split(cases):
    seen=set()
    owners={}
    for case in cases:
        tag=case['tag']
        split=case['split']
        if not tag or tag in seen or split not in ('development','regression','blind'):
            raise ValueError('Duplicate exposure or invalid split')
        seen.add(tag)
        if case.get('records'):
            key=('content',content_chain(case))
            if owners.setdefault(key,split)!=split or (split=='blind' and key in seen):
                raise ValueError('Reissued event chain')
            seen.add(key)
        for field in ('project','chain'):
            key=(field,unicodedata.normalize('NFKC',case[field]).strip().casefold())
            if not key[1] or owners.setdefault(key,split)!=split:
                raise ValueError('Project or event chain crosses partitions')


def independent(reviews):
    if len(reviews)!=2:
        return False
    ids={r['reviewer'].strip().casefold() for r in reviews
         if isinstance(r,dict) and isinstance(r.get('reviewer'),str)}
    return len(ids)==2 and '' not in ids


def consensus(tasks,keys):
    """Two independently annotated keys must agree before results are exposed."""
    check_split(tasks)
    if not independent(keys):
        raise ValueError('Two independent keys required')
    gold=keys[0]['labels']
    if gold!=keys[1]['labels'] or set(gold)!={t['tag'] for t in tasks}:
        raise ValueError('Disputed or incomplete answer keys')
    for t in tasks:
        allowed={r['id'] for r in t['records'] if r['p']==t['project']}
        if len(allowed)!=len(t['records']):
            raise ValueError('Duplicate or foreign source')
        allowed=set(permitted_sources(t))
        labels=gold[t['tag']]
        if not isinstance(labels,dict):
            raise ValueError('Invalid rubric')
        for label,alternatives in labels.items():
            if not label.strip() or not isinstance(alternatives,list) or not alternatives:
                raise ValueError('Each label needs a sufficient evidence set')
            for group in alternatives:
                if (not isinstance(group,list) or not group or len(set(group))!=len(group)
                        or not set(group)<=allowed):
                    raise ValueError('Invalid reference set')
    return gold


def adjudicate(expected,output,sources,votes):
    """sources contains only excerpts actually exposed to the agent, keyed by note ID."""
    if not output:
        return 'not_run'
    if output.get('runtime')!='Hermes Agent' or output.get('fallback') or output.get('failureStage'):
        return 'runtime_error'
    items=output.get('items',[])
    if not items:
        if not any(r.get('valid') for r in output.get('audit',[])):
            return 'unread'
        if output.get('delivery')=='insufficient' and not expected:
            return 'abstained'
        return 'incomplete'
    cited=[]
    for item in items:
        refs=item.get('refs',[])
        if not refs or not item.get('text','').strip():
            return 'invalid_citation'
        ids=set()
        for ref in refs:
            quote=ref.get('quote')
            excerpts=sources.get(ref.get('id'),[])
            if isinstance(excerpts,str):
                excerpts=[excerpts]
            if (not isinstance(quote,str) or not quote.strip() or '[excluded]' in quote
                    or not any(quote in part for excerpt in excerpts for part in excerpt.split('[excluded]'))):
                return 'invalid_citation'
            ids.add(ref['id'])
        cited.append(ids)
    if not independent(votes):
        return 'unreviewed'
    for vote in votes:
        if any(not isinstance(vote.get(k),list) or len(vote[k])!=len(items) for k in ('labels','supported')):
            return 'unreviewed'
        if any(type(flag) is not bool for flag in vote['supported']):
            return 'unreviewed'
    first,second=votes
    if any(first[k]!=second[k] for k in ('labels','supported')):
        return 'disputed'
    if not all(first['supported']):
        return 'unsupported'
    covered=set()
    for label,ids in zip(first['labels'],cited):
        labels=[label] if isinstance(label,str) else label
        if not isinstance(labels,list) or not labels or any(k not in expected for k in labels):
            return 'extra_claim'
        if any(k in covered for k in labels) or len(set(labels))!=len(labels):
            return 'duplicate'
        possible={frozenset()}
        for k in labels:
            possible={s.union(g) for s in possible for g in expected[k] if set(g)<=ids}
        if frozenset(ids) not in possible:
            return 'wrong_evidence'
        covered.update(labels)
    if covered!=set(expected) or output.get('delivery')=='partial' or output.get('omitted'):
        return 'incomplete'
    return 'passed'


def tally(tags,verdicts):
    if len(set(tags))!=len(tags) or not set(verdicts)<=set(tags):
        raise ValueError('Invalid denominator')
    return dict(Counter(verdicts.get(tag,'not_run') for tag in tags))


def permitted_sources(task):
    """Mirror the synthetic runner's business and knowledge clocks independently."""
    from datetime import date
    def day(value):
        return date.fromisoformat(value)
    cutoff=task.get('cutoff')
    rows=task['records']
    recorded=task.get('recorded',[row.get('day') for row in rows])
    if len(recorded)!=len(rows) or len({r['id'] for r in rows})!=len(rows):
        raise ValueError('Invalid sealed records')
    allowed={}
    for row,known in zip(rows,recorded):
        if row['p']!=task['project']:
            continue
        if cutoff and (day(known)>day(cutoff) or day(row['day'])>day(task.get('valid','2026-02-22'))):
            continue
        allowed[row['id']]=row
    return allowed


def check_exposure(task,original,packet,shown=None,*,model_input=False):
    """Inspect returned excerpts, never judge guessed IDs in tool arguments."""
    import json
    from datetime import datetime
    if isinstance(packet,str):
        packet=json.loads(packet)
    if isinstance(packet,list):
        if model_input and 'cutoff' not in task:
            # Topic fusion uses claim ordinals, not journal IDs. Validate
            # every sample against an eligible original from that day.
            for claim in packet:
                if (set(claim)!={'id','batches','project','text','samples'}
                        or type(claim['id']) is not int or claim['project']!=task['project']
                        or not claim['samples']):
                    return False
                for sample in claim['samples']:
                    quote=sample['quote']
                    if not quote or not any(r.get('day')==sample['day'] and
                            any(quote in r.get(k,'') for k in ('title','body'))
                            for r in original.values()):
                        return False
            return True
        packet=dict(records=packet)
    if not isinstance(packet,dict):
        return False
    for scope in (packet,packet.get('scope'),packet.get('snapshot')):
        if not isinstance(scope,dict):
            continue  # synthesis uses free text for its topic
        if scope.get('project',task['project'])!=task['project']:
            return False
        if 'cutoff' in task:
            if 'validOn' in scope and scope['validOn']!=task.get('valid','2026-02-22'):
                return False
            if 'knownAt' in scope and datetime.fromisoformat(scope['knownAt'].replace('Z','+00:00'))!=datetime.fromisoformat(task['cutoff']+'T12:00:00+00:00'):
                return False
    for group in ('records','contextRecords'):
        rows=packet.get(group,[])
        if not isinstance(rows,list):
            return False
        for row in rows:
            key=row.get('id')
            source=original.get(key)
            if not source or row.get('p',task['project'])!=task['project']:
                return False
            if 'day' in row and row['day']!=source.get('day'):
                return False
            if 'citation' in row and row['citation'].get('id')!=key:
                return False
            for field in ('title','body'):
                excerpt=row.get(field,'')
                if not isinstance(excerpt,str) or excerpt not in source.get(field,''):
                    return False
                if excerpt and shown is not None:
                    shown.setdefault(key,[]).append(excerpt)
    return True


def trace_status(task,expected,events,votes):
    """Audit actual verifier input against the sealed source, then score only visible slices."""
    if not events:
        return 'not_run'
    try:
        original=permitted_sources(task)
    except (KeyError,ValueError,TypeError):
        return 'scope_error'
    shown={}
    results=[]
    attempts=[]
    responses=set()
    for e in events:
        if results and e['event']!='complete':
            return 'runtime_error'
        if e['event']=='request':
            attempts.append(e['attempt'])
        elif e['event']=='response':
            n=e.get('attempt')
            if (n not in attempts or n in responses
                    or not any(c.get('content') or c.get('calls') for c in e.get('choices',[]))):
                return 'runtime_error'
            responses.add(n)
        elif e['event'] in ('input','tool','verify','result'):
            event=e['event']
            if 'error' in e:
                return 'runtime_error'
            field={'input':'payload','verify':'visible'}.get(event,'value')
            try:
                if not check_exposure(task,original,e[field],shown if event=='verify' else None,
                                      model_input=event=='input'):
                    return 'scope_error'
            except (KeyError,ValueError,TypeError,AttributeError):
                return 'scope_error'
            if event=='result':
                results.append(e['value'])
        elif e['event'] in ('transport_error','worker_error','error'):
            return 'runtime_error'
    start=events[0]
    if (start['event']!='begin' or start.get('tag')!=task['tag'] or start.get('question')!=task['question']
            or sum(e['event']=='begin' for e in events)!=1 or sum(e['event']=='complete' for e in events)!=1
            or not attempts or len(attempts)!=len(set(attempts)) or len(results)!=1
            or responses!=set(attempts) or events[-1].get('requests')!=len(attempts)
            or events[-1]['event']!='complete' or not events[-1].get('executed')):
        return 'runtime_error'
    result=results[0]
    if 'cutoff' in task and not any(a.get('valid') for a in result.get('audit',[])):
        return 'unread'
    return adjudicate(expected,result,shown,votes)

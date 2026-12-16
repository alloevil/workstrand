"""Paired journal comparison. Use only fixed synthetic inputs. Never read the user's workspace."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from collections import Counter
from contextlib import nullcontext
import json
import os
from pathlib import Path
from threading import Lock
from time import monotonic
from types import SimpleNamespace

from backend import entry, task_judgment
from tests.evaluate import Remote
from tests.extraction_cases import corpus, inputs, template_check
from tests.journal_eval import error_kind

ENGINES = ('legacy', 'light', 'langextract')


def measure(case, engine, chat):
    data, past = inputs(case)
    history = entry.recall(past, case.draft, data['projects'], case.project)
    replies = []
    def request(instruction, payload):
        raw = chat(instruction, payload)
        replies.append(raw)
        return raw
    model = SimpleNamespace(chat=request, dump=lambda v: json.dumps(v,ensure_ascii=False),
                            task_judgment=task_judgment)
    row = dict(key=case.key, engine=engine, draft=case.draft, replies=replies)
    try:
        items = entry.classify(model,data,history,engine)['items']
    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        return dict(row,error=error_kind(exc))
    template, checks = template_check(case,items)
    row.update(items=items, template=template, original_checks=checks)
    if engine!='legacy':
        pairs = [it['event']['type']+'.'+it['event']['stage'] for it in items]
        row['type'] = [p.split('.')[0] for p in pairs]==[p.split('.')[0] for p in case.expected]
        row['stage'] = [p.split('.')[1] for p in pairs]==[p.split('.')[1] for p in case.expected]
        row['joint'] = tuple(pairs)==case.expected
        row['grounding'] = all(grounded(item) for item in items)
    row['agenda_decision'] = any(
        i<len(case.expected) and case.expected[i]=='meeting.scheduled'
        and any(f['kind']=='decision' for f in it['facts']) for i,it in enumerate(items))
    return row


def grounded(item):
    raw = item['raw'].encode('utf-16-le')
    def matches(span,q):
        start,end=span
        return raw[start*2:end*2].decode('utf-16-le')==q and 0<=start<end<=len(raw)//2
    event=item['event']
    return ((not item['evidence'] or matches(event['span'],item['evidence']))
            and len(event['fields'])==len(item['fields']) and len(event['facts'])==len(item['facts'])
            and all(matches(field['span'],item['fields'][field['name']]) for field in event['fields'])
            and all(matches(span,fact['quote']) for span,fact in zip(event['facts'],item['facts'])))


def summary(rows, cases, engines=ENGINES):
    index={c.key:c for c in cases}
    ids={(r['key'],r['engine']) for r in rows}
    if (len(ids)!=len(rows) or any(r['engine'] not in engines or r['key'] not in index
                                   or r['draft']!=index[r['key']].draft for r in rows)):
        raise ValueError('Duplicate or unknown observation')
    report={}
    for engine in engines:
        subset=[r for r in rows if r['engine']==engine]
        stats=dict(expected=len(cases),missing=len(cases)-len(subset),
                   errors=dict(Counter(r['error'] for r in subset if 'error' in r)),
                   valid=sum('items' in r for r in subset),
                   template_hits=sum(r.get('template') is True for r in subset),
                   pending=[r['key'] for r in subset if 'template' in r and r['template'] is None],
                   agenda_decisions=[r['key'] for r in subset if r.get('agenda_decision')],
                   requests=sum(r.get('calls',0) for r in subset),
                   original_e2e=sum(bool(r.get('original_checks')) and all(v is True for v in r['original_checks'].values()) for r in subset))
        for check in ['type','stage','joint','grounding']:
            stats[check] = None if engine=='legacy' else sum(r.get(check) is True for r in subset)
        report[engine]=stats
    return report


def run(folder, remote, full=False, workers=4, engines=ENGINES):
    cases=corpus(full)
    count=len(cases)*len(engines)
    if (not engines or len(set(engines))!=len(engines) or set(engines)-set(ENGINES)
            or not count<=remote.budget<=count*2 or not 1<=workers<=4):
        raise ValueError('Invalid run size or budget')
    if 'langextract' in engines:
        from backend.langextract_adapter import library
        library()
    folder.mkdir(parents=True,exist_ok=False)
    settings=dict(engines=engines,full=full,budget=remote.budget,model=remote.options['MODEL_NAME'],
                  keys=[c.key for c in cases])
    (folder/'settings.json').write_text(json.dumps(settings,indent=2),encoding='utf8')
    pool_lock=Lock()
    extra=remote.budget-count
    rows=[]
    context=remote.session() if isinstance(remote,Remote) else nullcontext(remote)
    with context as send, (folder/'trace.jsonl').open('x',encoding='utf8') as trace:
        def job(c,engine):
            calls=0
            start=monotonic()
            def bounded(instruction,payload):
                nonlocal calls, extra
                with pool_lock:
                    if calls:
                        if calls>1 or extra<=0:
                            raise RuntimeError('Retry budget exhausted')
                        extra-=1
                    calls+=1
                return send(instruction,payload)
            return dict(measure(c,engine,bounded),calls=calls,elapsed_s=round(monotonic()-start,3))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            # Rotate order within each group of requests.
            futures=[pool.submit(job,c,engines[(i+j)%len(engines)])
                     for i,c in enumerate(cases) for j in range(len(engines))]
            for future in as_completed(futures):
                row=future.result()
                rows.append(row)
                trace.write(json.dumps(row,ensure_ascii=False)+'\n')
                trace.flush()
                print(f"{len(rows)}/{count}  {row['key']}  {row['engine']}  "
                      f"{row.get('error','done')}  {remote.calls}/{remote.budget} requests",flush=True)
    result=dict(settings,requests=remote.calls,scores=summary(rows,cases,engines))
    (folder/'report.json').write_text(json.dumps(result,indent=2),encoding='utf8')
    return result


def replay(folder):
    settings=json.loads((folder/'settings.json').read_text('utf8'))
    cases=corpus(settings['full'])
    index={c.key:c for c in cases}
    if list(index)!=settings['keys']:
        raise ValueError('Corpus changed')
    rows=[]
    for line in (folder/'trace.jsonl').read_text('utf8').splitlines():
        record=task_judgment.response(line)
        case=index[record['key']]
        if record['draft']!=case.draft:
            raise ValueError('Draft mismatch')
        # Never treat a failed transport as a successful model reply.
        responses=iter(record['replies'])
        def local(*_):
            reply=next(responses,None)
            if reply is None:
                raise RuntimeError('Missing recorded response')
            return reply
        rows.append(measure(case,record['engine'],local))
    return summary(rows,cases,settings['engines'])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    action=p.add_mutually_exclusive_group(required=True)
    action.add_argument('--live',type=Path,metavar='NEW_FOLDER')
    action.add_argument('--replay',type=Path)
    p.add_argument('--full',action='store_true')
    p.add_argument('--budget',type=int,default=125)
    args=p.parse_args()
    if args.live:
        result=run(args.live,Remote(os.environ,12,args.budget),args.full)
    else:
        result=replay(args.replay)
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    main()

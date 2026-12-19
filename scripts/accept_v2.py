"""Private synthetic acceptance. Each action is explicit. No real requests during preflight."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tests import acceptance_v2 as audit, blind_issuer as issuer, diagnostics as dx
from tests import retrieval_eval, v2_flow, vector_diagnostics, workweek
from scripts import independent_trials as trial
from scripts import parallel_review


def write(path,data):
    with path.open('xb') as f:
        f.write(issuer.encode(data))


def read(path):
    return json.loads(path.read_bytes())


def candidate():
    return dict(state=trial.state(), model=dx.ev.MODEL,
                runner=issuer.digest(Path(__file__).read_bytes()),
                embedding=vector_diagnostics.MODEL, hermes='0.19.0')


def preflight(python):
    if not __debug__:
        raise RuntimeError('Assertions are required')
    env=dict(os.environ,HERMES_PYTHON=str(python))
    env.pop('NVIDIA_API_KEY',None)
    def run(*args):
        subprocess.run(args,check=True,env=env)
    run(sys.executable,'-m','scripts.work_memory_docs')
    run(sys.executable,'-m','tests.unit_gate','tests.test_v2_gaps','tests.test_offline_retrieval','tests.test_lexicon','tests.test_qualified_alias',
        'tests.test_draft_scope','tests.test_evidence_controls','tests.test_review_export','tests.test_scope_controls','tests.test_wiki_scope',
        'tests.test_core','tests.test_v2',
        'tests.test_refactor','tests.test_delivery','tests.test_hermes_only','tests.test_semantic_quality',
        'tests.test_parallel_review','tests.test_diagnostics','tests.test_workweek')
    run(sys.executable,'-m','tests.longitudinal')
    run(python,'-I','-c',"from importlib.metadata import version; assert version('hermes-agent')=='0.19.0'")
    for module in ('tests.test_readers','tests.hermes_loopback'):
        run(sys.executable,'-m',module)


def cases(root):
    raw=(root/'sealed.json').read_bytes()
    if issuer.digest(raw)!=(root/'fingerprint').read_text(encoding='ascii'):
        raise ValueError('Scenario changed')
    tasks=json.loads(raw)['tasks']
    # Time ordering is fixed before annotation. Both modes see the same dated events.
    for task in tasks:
        task.update(chain=issuer.digest(issuer.encode(audit.content_chain(task))),split='blind')
        for row,day in zip(task['records'],('2025-11-05','2025-12-12','2026-01-15','2026-02-06')):
            row['day']=day
    known=[dict(t,split='regression',chain=issuer.digest(issuer.encode(audit.content_chain(t))))
           for t in workweek.scenarios()[0]]
    audit.check_split(known+tasks)
    return tasks


def freeze(root,limit):
    if not 1<=limit<=72:
        raise ValueError('An explicit ceiling between 1 and 72 is required')
    trial.issue(root)
    (root/'limit').write_text(str(limit),encoding='ascii')
    write(root/'plan.json',dict(candidate=candidate(),limit=limit))
    trial.author(root)
    tasks=cases(root)
    # The author model's answer key is deliberately excluded from the annotation packet.
    write(root/'questions.json',tasks)
    write(root/'key-template.json',dict(reviewer='',labels={t['tag']:{} for t in tasks}))


def verify(root):
    plan=read(root/'plan.json')
    if (candidate()!=plan['candidate'] or int((root/'limit').read_text())!=plan['limit']
            or not 1<=plan['limit']<=72 or cases(root)!=read(root/'questions.json')):
        raise ValueError('Frozen inputs, implementation or ceiling changed')
    return plan


def layers(root,python):
    # Same ledger for all calls. No real journal, SAG index or user model settings.
    with dx.budget(root) as broker, dx.environment(broker,python), TemporaryDirectory() as tmp, \
            patch.object(dx.ev.s,'DATA',Path(tmp)):
        trace=dx.Trace(root/'journey.jsonl',[broker.key,broker.token])
        with dx.observe(trace,broker):
            v2_flow.run(broker,root)
        if broker.blocked or broker.violation:
            raise RuntimeError('Execution halted')
    vector_diagnostics.fetch(root)
    encode=vector_diagnostics.encoder(root)
    results=retrieval_eval.offline_controls()
    results['historical']=results.pop('snapshot')
    results['vectors']=retrieval_eval.repository(encoder=encode)
    results['vectors_without_terms']=retrieval_eval.repository(encoder=encode,local_terms=False)
    write(root/'retrieval.json',results)


def run(root,python):
    plan=verify(root)
    tasks=cases(root)
    keys=[read(root/('key-'+n+'.json')) for n in ('1','2')]
    expected=audit.consensus(tasks,keys)
    if any((not expected[t['tag']]) != (t['tag']=='I04') for t in tasks):
        raise ValueError('Check answerability independently against the four task types')
    # Unique file prevents relabelling a retry as a first exposure.
    write(root/'gold.json',expected)
    write(root/'freeze.json',dict(gold=issuer.digest(issuer.encode(expected)),
                                 inputs=issuer.digest(issuer.encode(tasks))))
    for repeat in (False,True):
        for index in range(2):
            verify(root)
            workers=(2-index) if repeat else (index+1)
            pair=tasks[2*index:2*index+2]
            folder=root/('pair%d-%d'%(index+1,workers))
            left=plan['limit']-len(list((root/'attempts').iterdir()))
            if left<=0:
                return
            parallel_review.run(root,folder,python,pair,{t['tag']:expected[t['tag']] for t in pair},
                                min(left,18),workers=workers)
            for path in (folder/'runs').glob('*.jsonl'):
                events=[json.loads(line) for line in path.read_bytes().splitlines()]
                if any(e['event']=='transport_error' and e.get('status') in (401,402,403) for e in events):
                    raise RuntimeError('Provider blocked')
                task=next(t for t in pair if t['tag']==path.stem)
                if audit.trace_status(task,expected[path.stem],events,[])=='scope_error':
                    raise RuntimeError('Evidence boundary violation')
        if not repeat and plan['limit']-len(list((root/'attempts').iterdir()))>=14:
            layers(root,python)


def report(root):
    plan=verify(root)
    tasks=cases(root)
    gold=read(root/'gold.json')
    if read(root/'freeze.json')!=dict(gold=issuer.digest(issuer.encode(gold)),
                                      inputs=issuer.digest(issuer.encode(tasks))):
        raise ValueError('Rubric or task changed')
    results={}
    for repeat in (False,True):
        rows={}
        for i,t in enumerate(tasks):
            workers=2-i//2 if repeat else 1+i//2
            folder=root/('pair%d-%d'%(1+i//2,workers))
            path=folder/'runs'/(t['tag']+'.jsonl')
            events=[json.loads(line) for line in path.read_bytes().splitlines()] if path.is_file() else []
            key=folder/(t['tag']+'.votes.json')
            votes=read(key) if key.is_file() else []
            verdict=audit.trace_status(t,gold[t['tag']],events,votes)
            rows[t['tag']]=dict(workers=workers,status=verdict,
                requests=sum(e['event']=='request' for e in events),
                elapsed_ms=events[-1]['ms'] if events else None,
                tools=sum(e['event']=='tool' for e in events))
        results['control' if repeat else 'first']=dict(rows=rows,
            counts=audit.tally([t['tag'] for t in tasks],{k:v['status'] for k,v in rows.items()}))
    used=len(list((root/'attempts').iterdir()))
    if used>plan['limit']:
        raise ValueError('Request ledger exceeded')
    results.update(requests=used,limit=plan['limit'],
                   journey=read(root/'flow.json') if (root/'flow.json').is_file() else 'not_run',
                   retrieval={k:v['metrics'] for k,v in read(root/'retrieval.json').items()}
                             if (root/'retrieval.json').is_file() else 'not_run',
                   sag='not_run')
    return results


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('preflight','author','run','report'))
    parser.add_argument('--root',type=Path)
    parser.add_argument('--limit',type=int)
    parser.add_argument('--python',type=Path,default=Path(os.environ.get('HERMES_PYTHON') or sys.executable))
    args=parser.parse_args()
    if args.action!='preflight':
        if not args.root or args.root.resolve().is_relative_to(Path.cwd()):
            parser.error('Use a private folder outside the repository')
        root=args.root.resolve()
    if args.action=='report':
        print(json.dumps(report(root),ensure_ascii=False,indent=2))
    else:
        python=args.python.absolute()
        preflight(python)
        if args.action in ('author','run'):
            if os.name!='nt' or not dx.ev.nvidia_key.configured():
                parser.error('Requires a configured Windows host')
            if args.action=='author':
                freeze(root,args.limit or 0)
            else:
                run(root,python)

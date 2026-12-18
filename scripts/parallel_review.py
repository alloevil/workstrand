"""Opt-in synthetic Hermes regression. Two isolated processes share one guarded provider ledger."""
from concurrent.futures import ProcessPoolExecutor, as_completed
import argparse
import json
import multiprocessing as mp
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from unittest.mock import patch
from tests import blind_issuer as issuer, blind_quality as b, diagnostics as dx, core_eval as ev


def initialize(lock, deadline, halt, errors):
    global gate, next_at, stopped, failures
    gate, next_at, stopped, failures = lock, deadline, halt, errors


class SharedBroker(ev.Broker):
    @property
    def blocked(self):
        return stopped.is_set()

    @blocked.setter
    def blocked(self, value):
        if value:
            stopped.set()

    def reserve(self):
        with gate:
            time.sleep(max(0, next_at.value - time.monotonic()))
            attempt = super().reserve()
            next_at.value = self.next_at
            return attempt


def worker(root, folder, python, cap, task):
    tag = task['tag']
    broker = SharedBroker(root, ev.nvidia_key.obtain())
    broker.limit = cap
    if broker.blocked or broker.count >= cap:
        return tag, 'skipped', []
    path = folder / 'runs' / (tag + '.jsonl')
    trace = dx.Trace(path, [broker.key, broker.token])
    trace.add('begin', tag=tag, pid=os.getpid(), start=time.monotonic(), question=task['question'])
    ok = False
    try:
        with dx.environment(broker, python), TemporaryDirectory() as tmp, patch.object(
                b.s, 'DATA', Path(tmp)), patch.object(b.mem, 'now', return_value=b.instant('2026-02-01')) as clock:
            b.s.setup()
            with dx.observe(trace, broker):
                out = b.execute(task, clock)
            trace.add('result', value=out)
            ok = out.get('runtime') == 'Hermes Agent' and not out.get('fallback')
            if 'cutoff' in task:
                ok = ok and any(r['valid'] for r in out.get('audit', []))
    except Exception as exc:
        trace.add('error', error=type(exc).__name__)
        if str(exc) == 'Unexpected write':
            stopped.set()
    with failures.get_lock():
        failures.value += len(broker.errors)
        if failures.value >= 4:
            stopped.set()
    events = list(map(json.loads, path.read_text(encoding='utf8').splitlines()))
    attempts = [e['attempt'] for e in events if e['event'] == 'request']
    ok = bool(ok and attempts and not broker.errors)
    trace.add('complete', executed=ok, requests=len(attempts), end=time.monotonic())
    return tag, 'executed' if ok else 'error', attempts


def regression(root):
    for name, sha in json.loads((root/'seal.json').read_bytes()).items():
        if issuer.digest((root/name).read_bytes()) != sha:
            raise ValueError('Original fixture changed')
    tasks, labels, _ = issuer.generate(json.loads((root/'seed.json').read_bytes()))
    if issuer.encode(tasks) != (root/'inputs.json').read_bytes():
        raise ValueError('Use only the original synthetic cases')
    from scripts.transport_review import connection_error
    selected = []
    for task in tasks:
        trace = root/'runs'/(task['tag']+'.jsonl')
        if trace.exists() and connection_error(map(json.loads,trace.read_text(encoding='utf8').splitlines())):
            selected.append(task['tag'])
    if not selected:
        raise ValueError('No recorded connection failures')
    return [next(t for t in tasks if t['tag'] == k) for k in selected], {k:labels[k] for k in selected}


def run(root, folder, python, tasks, labels, budget, *, workers=2):
    if workers not in (1,2):
        raise ValueError("Expected one or two isolated workers")
    if not (root/'limit').is_file() or not (root/'attempts').is_dir() or budget <= 0:
        raise ValueError('Use an existing authorization ledger')
    with dx.budget(root) as broker:
        before = broker.count
        cap = min(before + budget, broker.limit)
        if before >= cap:
            raise ValueError('No remaining requests')
        folder.mkdir(exist_ok=False)
        (folder/'runs').mkdir()
        for name, obj in [('inputs',tasks), ('oracle',labels), ('candidate',issuer.freeze()),
                          ('plan',dict(before=before,cap=cap,workers=workers,runner=issuer.digest(Path(__file__).read_bytes())))]:
            (folder/(name+'.json')).write_bytes(issuer.encode(obj))
        (folder/'seal.json').write_bytes(issuer.encode({p.name:issuer.digest(p.read_bytes()) for p in folder.glob('*.json')}))
        issuer.verify(folder)
        ctx = mp.get_context('spawn')
        sync = ctx.Lock(), ctx.Value('d',0), ctx.Event(), ctx.Value('i',0)
        used = []
        with ProcessPoolExecutor(workers, mp_context=ctx, initializer=initialize, initargs=sync) as pool:
            futures = [pool.submit(worker,root,folder,python,cap,t) for t in tasks]
            for f in as_completed(futures):
                tag, status, attempts = f.result()
                used.extend(attempts)
                print(tag,status,attempts,flush=True)
        issuer.verify(folder)
        if sorted(used) != list(range(before+1,broker.count+1)) or broker.count > cap:
            raise RuntimeError('Ledger mismatch')
        print('Ledger',before,broker.count,'of',broker.limit,flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('python',type=Path)
    parser.add_argument('label')
    parser.add_argument('--requests',type=int,required=True)
    parser.add_argument('--suite',choices=['regression','week'],required=True)
    args = parser.parse_args()
    if not args.label.replace('-','').isalnum():
        parser.error('Invalid folder')
    root = args.root.resolve(strict=True)
    folder = root/args.label
    if args.suite == 'regression':
        tasks, labels = regression(root)
    else:
        from tests.workweek import scenarios
        tasks, labels = scenarios()
    run(root,folder,args.python.resolve(strict=True),tasks,labels,args.requests)
    if args.suite == 'regression':
        print(b.grade(folder))

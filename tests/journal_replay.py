"""Generate synthetic histories, then verify them without importing application code."""
import json
import random
from urllib.error import HTTPError


def scenario(seed, rounds):
    rng = random.Random(seed)
    # Always include replacement, stale write, deletion, restoration and restart.
    prefix = ['put', 'put', 'stale', 'delete', 'put', 'restart']
    for i in range(rounds):
        if i < len(prefix):
            yield prefix[i], 'a'
        else:
            yield rng.choice(['put', 'put', 'delete', 'stale', 'restart']), rng.choice('abcdefgh')


def minimize(trace, reproduces):
    """Delta debugging. Retain original step IDs so input data never changes."""
    if not trace or not reproduces(trace):
        return None
    size = len(trace) // 2
    while size:
        for index in range(0, len(trace), size):
            candidate = trace[:index] + trace[index+size:]
            if candidate and reproduces(candidate):
                trace = candidate
                break
        else:
            size //= 2
    return trace if reproduces(trace) else None


def replay(seed, rounds, save, read, restart, *, steps=None):
    expected, removed, trace = {}, {}, []
    rev = 0
    generated = steps is None
    if generated:
        steps = list(enumerate(scenario(seed, rounds)))
    for step, (action, key) in steps:
        trace.append([action, key])
        try:
            if action == 'restart':
                restart()
            elif action == 'stale':
                if save(rev - 1, []) is not None:
                    raise AssertionError('stale revision accepted')
            else:
                if action == 'put':
                    expected[key] = dict(id=key, p='QA', title=str(step), day='2026-12-14',
                                         time='12:00', body=f'synthetic {seed} / {step}')
                    removed.pop(key, None)
                elif key in expected:
                    removed[key] = expected.pop(key)
                if save(rev, [dict(x) for x in expected.values()]) != rev + 1:
                    raise AssertionError('incorrect revision after save')
                rev += 1
            state, journal = read()
            if state['rev'] != rev or state['rows'] != list(expected.values()):
                raise AssertionError('live records diverged')
            if not journal['ok']:
                raise AssertionError('valid history rejected')
            for rows, model in ((journal['rows'], expected),
                                ([item['note'] for item in journal['trash']], removed)):
                if len(rows) != len(model) or {x['id']: x for x in rows} != model:
                    raise AssertionError('journal contents diverged: ' + ('live' if model is expected else 'trash'))
        except Exception as exc:
            if not generated:
                raise
            exc.trace_prefix = steps[:len(trace)]
            print(f'Journal failure WS_SEED={seed} step={step} prefix={json.dumps(trace)}', flush=True)
            raise
    if generated:
        print(f'Journal replay seed={seed} steps={len(trace)} revision={rev}')


def accept(root, launch, seed=1827):
    from contextlib import ExitStack
    with ExitStack() as stack:
        def restart():
            nonlocal send
            stack.close()
            send = stack.enter_context(launch(root))

        def save(rev, rows):
            try:
                return send('/save', dict(rev=rev, rows=rows))['rev']
            except HTTPError as exc:
                if exc.code != 409:
                    raise
                return None

        send = stack.enter_context(launch(root))
        replay(seed, 100, save, lambda: (send('/state'), send('/journal', {})), restart)

# Pause at the SQLite boundary only. Both clients use the packaged HTTP API.
PAUSE = """
import sqlite3, time
from pathlib import Path
original_connect = sqlite3.connect
def pause(sql):
    if 'SELECT id,raw FROM notes' in sql and Path('armed').exists():
        Path('armed').rename('paused')
        deadline = time.monotonic() + 6
        while not Path('resume').exists():
            if time.monotonic() > deadline:
                Path('timeout').touch()
                return
            time.sleep(.01)
def connect(*args, **kwargs):
    conn = original_connect(*args, **kwargs)
    conn.set_trace_callback(pause)
    return conn
sqlite3.connect = connect
"""


def concurrent_accept(root, launch):
    import sqlite3
    import time
    from concurrent.futures import ThreadPoolExecutor
    from contextlib import closing

    with closing(sqlite3.connect(root/'data'/'desk.sqlite3')) as db:
        if db.execute('PRAGMA journal_mode=WAL').fetchone()[0] != 'wal':
            raise RuntimeError('WAL unavailable')
    with launch(root, prelude=PAUSE) as send, ThreadPoolExecutor(1) as pool:
        before = send('/state')
        after = [dict(id='new', p='Demo', day='2026-12-12', time='10:00', title='Next', body='new')]
        (root/'armed').touch()
        task = pool.submit(send, '/journal', {})
        try:
            deadline = time.monotonic() + 4
            while not (root/'paused').exists():
                if time.monotonic() > deadline or task.done():
                    raise RuntimeError('journal read barrier not reached')
                time.sleep(.01)
            saved = send('/save', dict(rev=before['rev'], rows=after))
            if saved['rev'] != before['rev'] + 1:
                raise RuntimeError('concurrent save failed')
        finally:
            (root/'resume').touch()
        old = task.result(timeout=8)
        new = send('/journal', {})
        if (root/'timeout').exists():
            raise RuntimeError('journal barrier timed out')
        if not old['ok'] or sorted(old['rows'], key=lambda x:x['id']) != sorted(before['rows'], key=lambda x:x['id']):
            raise AssertionError('reader mixed two committed revisions')
        if not new['ok'] or new['rows'] != after:
            raise AssertionError('next reader missed the commit')
        print('Packaged HTTP journal: overlapping read and save passed')

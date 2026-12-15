"""Ninety days of human edits in a disposable, cross-year SQLite workspace."""
from copy import deepcopy
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import server
from backend import memory_engine as mem
from workstrand import analyze, analyze_as_of


PROJECTS = ('Cedar', 'Lotus', 'Maple', 'Iris')
OWNERS = ('Lin', 'Alex', 'Robin', 'Bo')
TASK = 'TODO: Submit the review'
PLAN = 'Decision: Test all pages'
NEW_PLAN = 'Decision: Test one section'
START = date(2024, 11, 15)


def day(n):
    return (START + timedelta(days=n-1)).isoformat()


def stamp(n):
    return day(n)+'T09:00:00.000000+00:00'


def row(p, key, n, title, body='', **data):
    return dict(id=f'{p}-{key}', p=p, day=day(n), time='09:00', title=title, body=body, **data)


def change(notes, i, p, n):
    def add(key, title, body='', **extra):
        note = row(p, key, n, title, body, **extra)
        notes[note['id']] = note

    add(n, f'{p} log {n}')
    if n == 1:
        add('plan', PLAN, decisions=[dict(state='confirmed', version=1, quote=PLAN)])
        add('task', TASK, parent=p+'-plan', checks=[], closed=[])
        add('owner', 'Assignment', 'Owner: '+OWNERS[i])
    if n == 31+i:
        assignment = notes[p+'-owner']
        assignment['versions'] = [deepcopy(assignment)]
        assignment['body'] = 'Owner: '+OWNERS[(i+1) % len(OWNERS)]
    if n == 45+i:
        notes[p+'-plan']['decisions'].append(dict(state='withdrawn', version=1, quote=PLAN,
                                                 replacedBy=p+'-new'))
        add('new', NEW_PLAN, parent=p+'-plan', replaces=dict(id=p+'-plan', quote=PLAN),
            decisions=[dict(state='confirmed', version=1, quote=NEW_PLAN)])
    task = notes[p+'-task']
    if n-i in (12, 39, 64, 78):
        closed = n-i in (12, 64)
        task['closed'] = [TASK] if closed else []
        task['checks'].append(dict(quote=TASK, done=closed, day=day(n)))


def verify(report, i, p, n):
    assert report['project'] == p and report['day'] == day(n)
    assert not report['conflicts'] and not report['issues']
    assert all(e['source']['note'].startswith(p+'-') for e in report['edges'])
    owners = [e for e in report['edges'] if e['predicate'] == 'owner']
    owner_changed = n >= 31+i
    assert [e['object'] for e in owners] == ['Person:'+OWNERS[(i+owner_changed) % len(OWNERS)]]
    assert owners[0]['source']['version'] == 1+owner_changed
    task, = report['tasks']
    assert task['source']['note'] == p+'-task' and task['source']['quote'] == TASK
    assert task['done'] == (12 <= n-i < 39 or 64 <= n-i < 78)
    log = [(event['day'], event['type']) for event in report['events'] if event['status'] == 'manual']
    assert log == [(day(k+i), event) for k, event in [(12, 'checked'), (39, 'unchecked'),
                                                     (64, 'checked'), (78, 'unchecked')] if k+i <= n]
    states = {d['source']['quote']: d['state'] for d in report['decisions']}
    if n < 45+i:
        assert states == {PLAN: 'confirmed'} and not report['replacements']
    else:
        assert states == {PLAN: 'withdrawn', NEW_PLAN: 'confirmed'}
        edit, = report['replacements']
        assert edit['before']['note'] == p+'-plan' and edit['after']['note'] == p+'-new'
        assert edit['reviewTasks'] == ([] if task['done'] else [task['id']])


def run():
    with TemporaryDirectory() as tmp, patch.object(server, 'DATA', Path(tmp)), \
            patch.object(server, 'AUTO', False), patch.object(server, 'opt', side_effect=lambda k, d='': d), \
            patch.object(server, 'chat', side_effect=AssertionError('unexpected inference')):
        server.setup()
        notes = {}
        checkpoints = (30, 60, 90)
        for n in range(1, 91):
            for i, p in enumerate(PROJECTS):
                change(notes, i, p, n)
            if n == 25:
                del notes['Cedar-10']
            if n == 50:
                with server.db() as db:
                    removed, = mem.snapshot(db)['trash']
                assert removed['note']['id'] == 'Cedar-10'
                notes['Cedar-10'] = removed['note']
            with patch.object(mem, 'now', return_value=stamp(n)):
                data = server.update(dict(rev=n-1, rows=deepcopy(list(notes.values()))))
            assert data['rev'] == n
            for i, p in enumerate(PROJECTS):
                verify(analyze(data['rows'], p, day(n)), i, p, n)
            if n in checkpoints:
                assert server.update(dict(rev=n-1, rows=[])) is None
                server.setup()
                with server.db() as db:
                    snap = mem.snapshot(db)
                    assert snap['ok'] and server.state(db)['rev'] == n
                    assert {r['id']:r for r in snap['rows']} == notes
        # Query all checkpoints only after the later edits and deletion recovery.
        database = Path(tmp)/'desk.sqlite3'
        for n in (1, 12, 24, 25, 30, 31, 39, 45, 49, 50, 60, 64, 78, 90):
            for i, p in enumerate(PROJECTS):
                report = analyze_as_of(database, p, stamp(n))
                verify(report, i, p, n)
                assert ('Note:Cedar-10' in {e['id'] for e in report['entities']}) == (
                    i == 0 and n >= 10 and not 25 <= n < 50)
    print('90 synthetic days, 4 projects, 360 current views and 56 as-of views passed')


if __name__ == '__main__':
    run()

"""Synthetic status transitions through extraction, arbitration and both replay engines."""
import csv
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import random
import subprocess
from unittest.mock import patch

import server
from backend.events import work_id
from backend.task_judgment import ACTIVE, candidates
from workstrand import analyze


BANK = Path(__file__).with_name('benchmark') / 'work.tsv'
ACTIONS = ('completed', 'unchanged', 'cancelled', 'reopened', 'rescheduled')
HOLDOUT = {'零售', '品牌', '调研', 'Support', 'Release'}
DAY = '2026-12-14'


@dataclass(frozen=True)
class Case:
    key: str
    domain: str
    title: str
    foil: str
    message: str
    action: str
    when: str
    closed_control: bool = False

    @property
    def starts_done(self):
        return self.action == 'reopened' or self.closed_control


def corpus(split='all'):
    rows = list(csv.reader(BANK.read_text('utf8').splitlines(), delimiter='\t'))
    assert len(rows) == len({r[1] for r in rows}) == 105
    assert len({r[0] for r in rows}) == 21
    assert len({m for r in rows for m in r[2:7]}) == 525
    cases = []
    for i, row in enumerate(rows):
        assert len(row) == 8 and all(s and s == s.strip() for s in row)
        domain, title, *messages, due = row
        assert date.fromisoformat(due).isoformat() == due and due > DAY
        if split != 'all' and (domain in HOLDOUT) != (split == 'holdout'):
            continue
        others = [r[1] for r in rows if r[0] == domain and r[1] != title]
        assert len(others) == 4
        for j, (message, action) in enumerate(zip(messages, ACTIONS)):
            cases.append(Case(f'{i+1:03d}-{j+1}', domain, title, others[(i+j) % 4],
                              message, action, due if action == 'rescheduled' else ''))
    random.Random(1827).shuffle(cases)
    return cases


def reopen_cases():
    """Paired, already-completed tasks. Keep the three observed misses first."""
    originals = {c.key: c for c in corpus('holdout')}
    rows = list(csv.reader(BANK.with_name('reopen.tsv').read_text('utf8').splitlines(), delimiter='\t'))
    cases = []
    for key, control in rows:
        c = originals[key]
        assert c.action == 'reopened' and control.strip() and control != c.message
        cases.extend([c, Case(key + '-keep', c.domain, c.title, c.foil, control,
                              'unchanged', '', closed_control=True)])
    assert len({c.key for c in cases}) == len({c.message for c in cases}) == len(cases) == 50
    return cases


def scenario(case):
    def task(title, project):
        uid = sha256((project + title).encode()).hexdigest()[:12]
        return dict(id=uid, title=title, body='', time='09:00', day='2026-12-10', p=project,
                    corrections=[dict(text=title, kind='todo')])

    target, foil, other = task(case.title, case.domain), task(case.foil, case.domain), task(case.title, 'Other')
    uid = work_id(target, 'todo', case.title)
    rows = [target, foil, other]
    source = dict(id='update', title='', body=case.message, time='12:00', day=DAY, p=case.domain)
    if case.starts_done:
        quote = case.title + ' 已处理'
        previous = dict(workId=uid, action='completed', version=1, quote=quote)
        rows.append(dict(source, id='previous', day='2026-12-11', body=quote,
                         knowledge=dict(taskUpdates=[previous])))
    rows.append(source)
    pool = candidates(source, rows)
    assert {v['workId'] for v in pool} == {uid, work_id(foil, 'todo', case.foil)}, case.key
    return rows, pool, uid


def scripted(case, uid):
    change = dict(workId=uid, action=case.action, quote=case.message)
    if case.when:
        change['when'] = case.when
    return json.dumps(dict(summary='fixture', taskUpdates=[] if case.action == 'unchanged' else [change]))


def states(rows):
    tasks = {v['source']['note']: v for p in (rows[0]['p'], 'Other')
             for v in analyze(rows, p, DAY)['tasks'] if v['source']['note'] in {r['id'] for r in rows[:3]}}
    return [[v['done'], v.get('state', ''), v.get('when', '')] for v in (tasks[r['id']] for r in rows[:3])]


def parity(runs):
    script = """
    const {replayEvents} = require('./src/ontology')
    const data = JSON.parse(require('node:fs').readFileSync(0,'utf8'))
    process.stdout.write(JSON.stringify(data.map(rows=>{
      const view = replayEvents(rows,rows.at(-1).day)
      return rows.slice(0,3).map(x=>{
        const task=view.extract(x).items.find(o=>o.k==='todo' && o.v===x.title)
        return [task.done,task.state||'',task.when||'']
      })
    })))
    """
    output = subprocess.check_output(['node', '-e', script], input=json.dumps([r for _, r, _ in runs]).encode())
    replayed = json.loads(output)
    assert len(replayed) == len(runs)
    for (key, _, expected), actual in zip(runs, replayed):
        assert actual == expected, (key, actual, expected)


def ratio(n, d):
    return n/d if d else None


def metrics(results):
    # Failure includes malformed responses and disagreements, even on no-change examples.
    totals = len(results)
    correct = sum(r['correct'] for r in results)
    closed = sum(r['false_close'] for r in results)
    risk = sum(not r['starts_done'] and r['expected'] in ('unchanged', 'rescheduled') for r in results)
    closed_controls = sum(r['starts_done'] and r['expected'] == 'unchanged' for r in results)
    false_reopens = sum(r['expected'] == 'unchanged' and r['actual'] == 'reopened' for r in results)
    reopens = sum(r['expected'] == 'reopened' for r in results)
    reopened = sum(r['actual'] == r['expected'] == 'reopened' for r in results)
    positives = sum(r['expected'] == 'completed' for r in results)
    predicted = sum(r['completions'] for r in results)
    tp = sum(r['actual'] == r['expected'] == 'completed' for r in results)
    return dict(cases=totals, exact_matches=correct, accuracy=ratio(correct, totals),
                predicted_completions=predicted, completion_precision=ratio(tp, predicted), completion_recall=ratio(tp, positives),
                missed_completions=positives-tp, false_closures=closed, open_controls=risk,
                missed_reopens=reopens-reopened, reopen_recall=ratio(reopened, reopens),
                false_reopens=false_reopens, closed_controls=closed_controls,
                false_reopen_rate=ratio(false_reopens, closed_controls),
                false_closure_rate=ratio(closed, risk), wrong_task=sum(r['wrong_task'] for r in results),
                errors=sum(bool(r['error']) for r in results),
                by_action={a: [sum(r['correct'] for r in results if r['expected'] == a),
                               sum(r['expected'] == a for r in results)] for a in ACTIONS},
                failures=[r for r in results if not r['correct']])


def evaluate(cases, chat=None):
    runs, results = [], []
    for case in cases:
        rows, pool, uid = scenario(case)
        if chat is None:
            original = states(rows)
            start = [True, 'completed', ''] if case.starts_done else [False, '', '']
            assert original == [start, [False, '', ''], [False, '', '']], case.key
            runs.append((case.key, rows[:-1]+[dict(rows[-1])], original))
        error = ''
        try:
            with patch.object(server, 'chat', side_effect=chat) as call:
                if chat is None:
                    def fixture(instruction, payload):
                        if case.starts_done and ACTIVE in instruction:
                            return '{"taskUpdates":[]}'
                        return scripted(case, uid)
                    call.side_effect = fixture
                result = server.extract(rows[-1], pool)
                rows[-1]['knowledge'] = result
                if chat is None:
                    assert call.call_count == (3 if case.starts_done else 2)
        except (ValueError, TypeError, KeyError, IndexError, AttributeError) as exc:
            if chat is None:
                raise
            error = type(exc).__name__
        actual = states(rows)
        runs.append((case.key, rows, actual))
        done, state, when = actual[0]
        changed_other = any(any(s) for s in actual[1:])
        action = 'unchanged' if not state or (case.starts_done and state == 'completed') else state
        correct = (not error and not changed_other and case.action == action and case.when == when
                   and done == (case.closed_control or case.action in ('completed', 'cancelled')))
        results.append(dict(key=case.key, expected=case.action, actual=action, when=when, correct=correct,
                            starts_done=case.starts_done,
                            false_close=not case.starts_done and case.action in ('unchanged', 'rescheduled') and done,
                            completions=int(action == 'completed')+sum(s[1] == 'completed' for s in actual[1:]),
                            wrong_task=changed_other, error=error))
    parity(runs)
    return metrics(results)

"""Offline, fixed-label transition checks. No network, private notes or model."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

from backend.capture import evidence
from backend.events import replay

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'benchmark'


def load(name):
    return (DATA / name).read_text('utf-8')


def cases(split, scenarios):
    for number, line in enumerate(load(split + '.tsv').splitlines(), 1):
        label, prompt = line.split('\t')
        for cn, en, history in scenarios[split]:
            english = not re.search('[一-鿿]', prompt)
            name = en if english else cn
            task = 'We will submit the ' + name + ' tomorrow' if english else '明天提交' + name
            done = name + (' was submitted' if english else '已提交')
            rows = []

            def add(uid, body, day, title=''):
                rows.append(dict(taskMode='legacy', id=uid, body=body, title=title, p='Pilot', time='09:00',
                                 day=f'2026-12-{day:02}'))

            if history == 'repeat':
                add('old', task, 4)
                add('done', done, 5)
            add('target', task, 6)
            if history == 'delayed':
                add('delay', name + (' was moved to Thursday' if english else '改到周四'), 7)
            if history == 'parallel':
                add('other', 'We will review the ' + name + ' tomorrow' if english else '明天复核' + name, 7)
            if history == 'reopened':
                add('done', done, 7)
                add('open', name + (' was reopened' if english else '重新开启'), 8)
            parts = prompt.replace('@', name).split('|')
            if label == 'conflict':
                for j, part in enumerate(parts):
                    add('event' + str(j), part, 9)
            else:
                add('event', parts[-1], 9, parts[0] if len(parts) > 1 else '')
            if history == 'parallel':
                # The user explicitly replied to the submission, not its sibling review.
                for row in rows:
                    if row['id'].startswith('event'):
                        row['parent'] = 'target'
            yield f'{number}/{history}', label, rows[::-1]


def python_view(rows):
    _, states, events = replay(rows, evidence, lambda x, q: x['id'])
    return [sorted([uid, v['done'], v.get('state'), v.get('when') or ''] for (uid, _), v in states.items()),
            [[e['source'], e['type'], e['status'], e.get('target'), e.get('reason')] for e in events]]


def evaluate(split):
    for line in load('SHA256SUMS').splitlines():
        sha, path = line.split()
        if hashlib.sha256(load(path).encode()).hexdigest() != sha:
            raise ValueError('Benchmark inputs changed')
    spec = json.loads(load('scenarios.json'))
    families = [set(line.split('\t')[1] for line in load(s + '.tsv').splitlines()) for s in ('dev', 'test')]
    assert families[0].isdisjoint(families[1])
    fixtures = list(cases(split, spec))
    assert len(set(json.dumps(rows) for _, _, rows in fixtures)) == len(fixtures)
    code = """
    const {replayEvents}=require('./src/ontology')
    const input=JSON.parse(require('fs').readFileSync(0,'utf8'))
    process.stdout.write(JSON.stringify(input.map(rows=>{
      const view=replayEvents(rows,'2026-12-09')
      return [rows.flatMap(x=>view.extract(x).items.filter(i=>['todo','risk'].includes(i.k))
        .map(i=>[x.id,i.done,i.state,i.when||''])).sort(),
        view.events.map(e=>[e.source.x.id,e.type,e.status,e.target?.x.id,e.reason])]
    })))
    """
    web = json.loads(subprocess.check_output(['node', '-e', code], cwd=ROOT.parent,
                     input=json.dumps([r for _, _, r in fixtures]).encode()))
    scores = Counter()
    misses = []
    assert len(web) == len(fixtures)
    for (case, label, rows), browser in zip(fixtures, web):
        states, events = python_view(rows)
        assert browser == [states, events], (case, browser, states, events)
        current = [e for e in events if e[0].startswith('event')]
        applied = [(kind, target) for _, kind, status, target, _ in current if status == 'applied']
        safe = label in ('hold', 'conflict')
        scores['mustHold' if safe else 'mustChange'] += 1
        history = case.split('/')[1]
        prior = {'delayed': 'rescheduled', 'reopened': 'reopened'}.get(history)
        expected = prior if safe else label
        due = '2026-12-11' if label == 'rescheduled' else ('2026-12-10' if history == 'delayed' else '')
        target = ['target', expected in ('completed', 'cancelled'), expected, due]
        correct = target in states and applied == ([] if safe else [(label, 'target')])
        if history == 'parallel':
            correct &= ['other', False, None, ''] in states
        if history == 'repeat':
            correct &= ['old', True, 'completed', ''] in states
        if label == 'conflict':
            correct &= [e[2] for e in current] == ['conflict', 'conflict']
        if not correct:
            misses.append(case)
            if safe or applied:
                scores['falseTransitions'] += 1
        scores['exact'] += int(correct)
    total = len(fixtures)
    print(split, total, dict(scores), 'misses:', misses[:12])
    return (scores['falseTransitions'] <= spec['maximumFalseTransitions'] and
            scores['exact'] / total >= spec['minimumExact'] and (split != 'test' or total >= 500))


if __name__ == '__main__':
    splits = sys.argv[1:] or ['dev', 'test']
    sys.exit(0 if all(evaluate(s) for s in splits) else 1)

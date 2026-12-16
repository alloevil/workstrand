"""Evaluate template choices on single-entry contrasts separately from the original 12 drafts."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import nullcontext
from threading import Lock
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace

from backend import entry, task_judgment
from tests import journal_eval as journal
from tests.evaluate import Remote
from tests.journal_rubric import canonical
from tests.template_cases import cases


ALL = {c.key: c for c in cases()}
# Five complete pairs, chosen before observing predictions. Leave two calls for retries.
SMOKE = {k: c for k, c in ALL.items() if k[:-1] in ('en-01-', 'zh-02-', 'zh-03-', 'zh-24-', 'en-25-')}
TARGET = 95


def history(case):
    if not case.preferred:
        return []
    return [dict(p=case.project, title=case.past, body='', day='2026-02-04',
                 organised=dict(template=case.preferred, corrected=True, fields={}))]


def verdict(case, label):
    """Reject clear stage reversals. Keep unfamiliar names open for independent review."""
    name = canonical(label)
    if name in map(canonical, case.aliases):
        return 'pass'
    if not name or case.state == 'empty' or case.aliases == (case.preferred,):
        return 'fail'
    other = ALL[case.key[:-1] + ('b' if case.key.endswith('a') else 'a')]
    if name in map(canonical, other.aliases):
        return 'fail'
    return 'pending'


def predict(case, chat):
    attempts = []

    def send(instruction, payload):
        raw = chat(instruction, payload)
        attempts.append(raw)
        return raw

    model = SimpleNamespace(chat=send, dump=lambda v: json.dumps(v, ensure_ascii=False),
                            task_judgment=task_judgment)
    projects = [case.project] if case.project else []
    data = dict(draft=case.draft, projects=projects, selected=case.project)
    row = dict(case=case.key, draft=case.draft, attempts=attempts)
    try:
        result = entry.classify(model, data, entry.recall(history(case), case.draft, projects, case.project))
    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        return dict(row, error=journal.error_kind(exc), verdict='error')
    items = result['items']
    if len(items) != 1 or items[0]['raw'] != case.draft:
        return dict(row, items=items, verdict='fail', error='boundary')
    item = items[0]
    return dict(row, items=items, label=item['template'], verdict=verdict(case, item['template']),
                cited=bool(item['sources']))


def review_sheet(rows):
    # Show unrecognized candidates without scores or the accepted aliases.
    return [dict(key=row['case'], round=row['round'], draft=row['draft'],
                 intent=ALL[row['case']].state, candidate=row['label'], accept=None)
            for row in rows if row['verdict']=='pending']


def adjudicate(rows, decisions):
    """Only exact, pending candidates can be resolved. Never mutate the original observations."""
    sheet = review_sheet(rows)
    if not isinstance(decisions, list) or len(sheet) != len(decisions):
        raise ValueError('Expected all pending candidates')
    votes = {}
    for source, vote in zip(sheet, decisions):
        if (not isinstance(vote, dict) or type(vote.get('accept')) is not bool
                or dict(vote, accept=None) != source):
            raise ValueError('Change only the accept booleans')
        votes[source['key'], source['round']] = vote['accept']
    return [dict(row, verdict='pass' if votes[row['case'], row['round']] else 'fail')
            if row['verdict']=='pending' else row for row in rows]


def summarize(rows, selected, repeat):
    by_case = defaultdict(dict)
    by_pair = defaultdict(list)
    counts = Counter()
    languages = Counter()
    pinned = Counter()
    for row in rows:
        case = selected[row['case']]
        key = case.key, row['round']
        if not 1 <= key[1] <= repeat or row['draft'] != case.draft or key[1] in by_case[key[0]]:
            raise ValueError('Unrecognized or duplicate observation')
        by_case[key[0]][key[1]] = row
        by_pair[key[1], key[0][:-1]].append(row)
        counts[row['verdict']] += 1
        if row['verdict'] == 'pass':
            languages[case.language] += 1
        if case.preferred:
            reuse = case.aliases == (case.preferred,)
            if reuse and row['verdict'] == 'pass' and row['cited']:
                pinned['reused_with_source'] += 1
            if not reuse and row['verdict'] == 'pass':
                pinned['switched_stage'] += 1
    total = len(selected)*repeat
    stable = sum(len(by_case[k]) == repeat and all(r['verdict']=='pass' for r in by_case[k].values())
                 for k in selected)
    consistent = sum(len(by_case[k]) == repeat and all('label' in r for r in by_case[k].values())
                     and len({canonical(r['label']) for r in by_case[k].values()}) == 1 for k in selected)
    paired = sum(len(pair)==2 and all(r['verdict']=='pass' for r in pair) for pair in by_pair.values())
    return dict(confirmed=[counts['pass'], total], pending=counts['pending'], failed=counts['fail'],
                errors=counts['error'], missing=total-len(rows), target_percent=TARGET,
                target_met=(len(selected)==len(ALL) and len(rows)==total and counts['pass']*100>=TARGET*total),
                pairs=[paired, total//2], passed_all_rounds=[stable,len(selected)],
                same_label_across_rounds=[consistent,len(selected)] if repeat>1 else None,
                by_language={lang:[languages[lang],sum(c.language==lang for c in selected.values())*repeat]
                             for lang in ('zh','en')},
                history={metric:[pinned[metric],sum(bool(c.preferred) and (c.aliases==(c.preferred,))==reuse
                         for c in selected.values())*repeat] for metric,reuse in
                         [('reused_with_source',True),('switched_stage',False)]},
                needs_review=[f"{r['round']}/{r['case']}" for r in rows if r['verdict']=='pending'])


def run(folder, remote, full=False, repeat=1, workers=1):
    """Separate reports keep the regression suite comparable. All inputs are fictional."""
    if repeat not in (1, 3):
        raise ValueError('Choose one or three rounds')
    selected = ALL if full else SMOKE
    if workers not in (1, 2, 3, 4):
        raise ValueError('Expected one to four workers')
    remaining = remote.budget - (len(journal.DRAFTS)+len(selected))*repeat
    if remaining < 0:
        raise ValueError('Insufficient request budget')
    lock = Lock()
    folder.mkdir(parents=True, exist_ok=False)
    manifest = dict(full=full, repeat=repeat, workers=workers, prompt_sha256=hashlib.sha256(entry.JOURNAL.encode()).hexdigest(),
                    model=remote.options['MODEL_NAME'], budget=remote.budget)
    (folder/'settings.json').write_text(json.dumps(manifest, indent=2), encoding='utf8')
    reports, rows = [], []
    context = remote.session() if isinstance(remote, Remote) else nullcontext(remote)
    with context as send:
        def bounded(instruction, payload):
            nonlocal remaining
            draft = json.loads(payload)['draft']
            with lock:
                if draft in seen:
                    if remaining <= 0:
                        raise ValueError('Format retry limit reached')
                    remaining -= 1
                if draft in journal.DRAFTS.values() and draft not in seen:
                    print(f'Original draft {len(seen)+1}/{len(journal.DRAFTS)}', flush=True)
                seen.add(draft)
            return send(instruction, payload)

        for n in range(1,repeat+1):
            seen = set()
            print(f'Round {n}/{repeat} - original 12', flush=True)
            with (folder/f'journal-{n}.jsonl').open('x', encoding='utf8') as trace:
                reports.append(journal.evaluate(bounded, trace=trace))
            with (folder/f'templates-{n}.jsonl').open('x', encoding='utf8') as trace:
                with ThreadPoolExecutor(max_workers=workers) as pool:
                    tasks = [pool.submit(predict, case, bounded) for case in selected.values()]
                    for task in as_completed(tasks):
                        row = dict(task.result(), round=n)
                        trace.write(json.dumps(row, ensure_ascii=False)+'\n')
                        trace.flush()
                        rows.append(row)
                        print(f"Round {n}/{repeat} - {row['case']} - {remote.calls}/{remote.budget} requests",flush=True)
    result = dict(manifest, calls=remote.calls, journal=reports, templates=summarize(rows,selected,repeat))
    (folder/'review.json').write_text(json.dumps(review_sheet(rows), ensure_ascii=False, indent=2), encoding='utf8')
    (folder/'report.json').write_text(json.dumps(result,indent=2),encoding='utf8')
    return result


def replay(folder, review=None):
    """Regrade the recorded final outputs offline. Ignore any saved verdict or score."""
    settings = json.loads((folder/'settings.json').read_text('utf8'))
    selected = ALL if settings['full'] else SMOKE
    repeat = settings['repeat']
    rows, reports = [], []
    for n in range(1,repeat+1):
        baseline = folder/f'journal-{n}.jsonl'
        if baseline.exists():
            reports.append(journal.evaluate(None, journal.recordings(baseline)))
        path = folder/f'templates-{n}.jsonl'
        if not path.exists():
            continue
        for line in path.read_text('utf8').splitlines():
            saved = task_judgment.response(line)
            case = selected[saved['case']]
            if saved['round'] != n or saved['draft'] != case.draft:
                raise ValueError('Recording does not match this fixture')
            attempts = saved['attempts']
            if not attempts:
                continue
            row = predict(case, lambda *_: attempts[-1])
            rows.append(dict(row, round=n))
    result = dict(journal=reports, templates=summarize(rows,selected,repeat))
    if review is not None:
        votes = json.loads(review.read_text('utf-8-sig'))
        result['reviewed_templates'] = summarize(adjudicate(rows,votes),selected,repeat)
    return result


def main(args=None):
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--live', action='store_true')
    action.add_argument('--replay', type=Path, metavar='FOLDER')
    parser.add_argument('--review', type=Path, help='Adjudicate pending template variants during offline replay')
    parser.add_argument('--full', action='store_true', help='Use all 100 contrasts instead of the 10-case sample')
    parser.add_argument('--repeat', type=int, choices=(1,3), default=1)
    parser.add_argument('--workers', type=int, choices=range(1,5), default=1)
    parser.add_argument('--budget', type=int, default=24, help='Total API cap, retries included')
    options = parser.parse_args(args)
    if options.live:
        if options.review:
            parser.error('Use --review only during offline replay')
        size = len(journal.DRAFTS)+len(ALL if options.full else SMOKE)
        if not size*options.repeat <= options.budget <= 2*size*options.repeat:
            parser.error(f'Choose a total budget of {size*options.repeat} to {2*size*options.repeat} calls')
        remote = Remote(os.environ,12,options.budget)
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
        folder = Path('dist/journal-evaluations') / ('templates-'+stamp)
        result = run(folder,remote,options.full,options.repeat,options.workers)
        print('Local trace folder', folder)
    else:
        result = replay(options.replay, options.review)
    print(json.dumps(result,indent=2))
    score = result.get('reviewed_templates', result['templates'])
    passed, total = score['confirmed']
    return int(not score['target_met'] if total >= len(ALL) else passed != total)


if __name__ == '__main__':
    raise SystemExit(main())

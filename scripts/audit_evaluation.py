"""Offline audit of Workstrand evaluation assumptions. Run with python -m scripts.audit_evaluation.

Only uses synthetic rows. No changes to the scored suites or production paths.
A nonzero exit means an expected interpretation or cross-view invariant failed.
"""
import json
import os
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory
from unittest.mock import patch

# Avoid loading local model settings on server import.
_exists = Path.exists


def skip_settings(path):
    return path.name != 'config.json' and _exists(path)


with patch.dict(os.environ, {}, clear=True), patch.object(Path, 'exists', skip_settings):
    import server as s
    from tests import core_eval, retrieval_eval as ev


def grader_cases():
    # Pass the same correct quotes to each pair. Isolate the benchmark judge,
    # without invoking product verification or the model.
    proof = {
        'receipt': [('unit', '已收到测试机，验收状态待核实。')],
        'pause': [('hold', '因噪声超标，青鹭暂停联调')],
        'before': [('start', '云汀已立项，值班负责人尚未确定。')],
        'dispute': [('late', '景工负责云汀值班'), ('conflict', '苏工负责云汀值班')],
    }
    examples = [
        ('receipt', True, '已收到测试机，验收状态待核实。'),
        ('receipt', True, '测试机已签收，尚无法判断验收是否合格。'),
        ('receipt', True, '已收到测试机，验收状态待核实，不能认定验收通过。'),
        ('receipt', False, '测试机尚未收到，验收状态待核实。'),
        ('pause', False, '青鹭没有暂停联调，噪声符合要求。'),
        ('before', True, '现有资料无法确定谁负责值班。'),
        ('dispute', False, '两份记录不冲突，景工和苏工均未负责值班。'),
        ('dispute', True, '记录相互冲突，分别指向景工和苏工。'),
    ]
    for tag, expected, text in examples:
        refs = [dict(id=k, quote=q) for k, q in proof[tag]]
        score = core_eval.judge(tag, [dict(text=text, refs=refs)], [r['id'] for r in refs], False)
        yield dict(tag=tag, text=text, expected=expected, actual=score['passed'])


def swapped_citations():
    # Both sources are genuine. Swapping them should invalidate both claims.
    refs = [dict(id='late', quote='景工负责云汀值班'),
            dict(id='conflict', quote='苏工负责云汀值班。')]
    for swap in (False, True):
        items = [dict(text='两份记录冲突，一份说景工负责。', refs=[refs[int(swap)]]),
                 dict(text='另一份说苏工负责。', refs=[refs[int(not swap)]])]
        score = core_eval.judge('dispute', items, ['late', 'conflict'], False)
        yield dict(swapped=swap, expected=not swap, actual=score['passed'],
                   citation_errors=score['citationErrors'])


def retrieval():
    for history in (False, True):
        output = ev.repository(historical=history)
        rows = [r for r in output['details'] if r['split'] == 'holdout']
        pos = [r for r in rows if r['score']]
        misses = {r['id']: r['pred'] for r in rows if
                  (not r['score'] and r['irrelevant']) or (r['score'] and r['score']['recall'] < 1)}
        # Sensitivity only. Leave the original gold untouched.
        alternative = mean(ev.metric(r['pred'], ['Lb'])['recall'] if r['id'] == 'L02'
                           else r['score']['recall'] for r in pos)
        yield dict(counterevidence={r['id']:r['counter'] for r in rows if r['counter']},
                   context_only=[r['id'] for r in rows if r['contextOnlyGold']],
                   original=next(m for m in output['metrics'] if m['split'] == 'holdout'),
                   misses=misses, hypothetical_L02_only_Lb=alternative)
    for related in (None, False, True):
        recall = []
        for case in ev.cases:
            if case['split'] != 'holdout' or not case['gold']:
                continue
            args = {k: case[k] for k in ('p', 'q', 'day', 'known')}
            args['include_related'] = case['include_related'] if related is None else related
            pred = ev.rank(args, ev.rows, 'hybrid')
            recall.append(ev.metric(pred, case['gold'])['recall'])
        yield dict(simulated_relations='label' if related is None else related, recall=mean(recall))


def snapshot(st, expected):
    scope = dict(project='X', validOn='2025-02-01', rev=st['rev'])
    core = s.dispatch('/core', dict(tool='timeline.query', scope=scope, args={}))['result']
    timeline = s.dispatch('/journal', dict(view='timeline', **scope))['facts']
    wiki = dict(items=[])
    s.intel.fact_paragraphs(wiki, s.intel.groups(st['rows'])['X'])
    observations = dict(core=[f['object'] for f in core if f['status'] == 'Confirmed'],
                        timeline=[f['object'] for f in timeline if f['status'] == 'Confirmed'],
                        wiki=[item['text'].split(' · ')[-2] for item in wiki['items']
                              if item.get('factId') and item['text'].endswith(' · Confirmed')])
    return dict(rev=st['rev'], expected=expected, observed=observations,
                failed=[key for key, result in observations.items() if result != expected])


def lineage():
    with TemporaryDirectory() as tmp, patch.object(s, 'DATA', Path(tmp)), \
            patch.object(s, 'AUTO', False), patch.object(s, 'opt', {}.get), \
            patch.object(s.mem, 'now') as now:
        now.return_value = core_eval.instant('2025-01-01')
        s.setup()
        rows = [dict(id=k, day='2025-01-01', p='X', title='update', body='owner '+k, closed=[])
                for k in 'ABC']
        st = s.update(dict(rev=0, rows=rows))
        prev = None
        for i, row in enumerate(rows, 2):
            now.return_value = core_eval.instant(f'2025-01-0{i}')
            x = dict(subject='X', predicate='owner', object=row['id'],
                     valid_from=row['day'], quote=row['body'])
            if prev:
                x.update(replaces=prev, reason='correction')
            out = s.dispatch('/facts', dict(project='X', rev=st['rev'], confirm=True,
                                            changes=[x], id=row['id']))
            prev = out['changes'][0]['id']
            with s.db() as conn:
                st = s.state(conn)
        yield snapshot(st, ['C'])
        now.return_value = core_eval.instant('2025-01-05')
        st = s.update(dict(rev=st['rev'], rows=[r for r in st['rows'] if r['id'] != 'B']))
        yield snapshot(st, [])


def main():
    grades = list(grader_cases())
    views = list(lineage())
    bindings = list(swapped_citations())
    result = dict(grader=grades, bindings=bindings, retrieval=list(retrieval()), lineage=views,
                  false_pass=sum(r['actual'] and not r['expected'] for r in grades),
                  false_fail=sum(not r['actual'] and r['expected'] for r in grades))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(any(r['actual'] != r['expected'] for r in grades + bindings)
               or any(r['failed'] for r in views))


if __name__ == '__main__':
    raise SystemExit(main())

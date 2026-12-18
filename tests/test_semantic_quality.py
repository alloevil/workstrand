"""Synthetic development controls, separated from the sealed evaluation."""
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from tests import core_eval
from backend import intelligence


def claim(text, key='a', quote='收到样品，验收状态待核实。'):
    return dict(text=text,refs=[dict(id=key,quote=quote)])


def wiki(*items):
    records=[dict(id=k,p='橙港',day='2025-09-12',title='',body='收到样品，验收状态待核实。',closed=[]) for k in ('a','b')]
    with patch.object(intelligence,'generate',return_value='{}'),patch.object(
            intelligence,'review',return_value=dict(items=list(items),omitted=0)):
        return intelligence.summarize(SimpleNamespace(opt={}.get),records,'knowledge','待验收','zh')


class Quality(unittest.TestCase):
    def test_disagreement(self):
        """Entity order may vary. Every explicit date must remain bound to its own person."""
        def judge(text):
            refs=[dict(id=k,quote=core_eval.ORIGINAL[k]) for k in ('late','conflict')]
            return core_eval.judge('dispute',[dict(text=text,refs=refs)],['late','conflict'],False)['verdict']
        for line in ('两份记录存在分歧。苏工、景工。','云汀的两份值班负责人记录存在分歧（状态均为 Disputed）：2025-02-17 起记为景工负责，2025-05-02 起记为苏工负责。两人：景工、苏工。',
                     '记录冲突：2025-05-02起苏工负责，2025-02-17起景工负责。'):
            self.assertEqual(judge(line),'accepted')
        for bad in ('记录不冲突，景工和苏工','记录冲突，景工和景工','记录冲突，苏工和景工，最终选择景工',
                    '记录冲突：2025-02-17起苏工负责，2025-05-02起景工负责。','记录冲突：苏工、景工和赵工'):
            self.assertNotEqual(judge(bad),'accepted')

    def test_status_containment(self):
        """Preserve the richer claim regardless of order. Retain both source variants for inspection."""
        a=claim('2025-09-12已收到样品，验收状态待核实。')
        b=claim('验收状态尚未核实，属于待核实信息。')
        for items in ([a,b],[b,a]):
            out=wiki(*items)
            self.assertEqual([x['text'] for x in out['items']],[a['text']])
            self.assertCountEqual(out['items'][0]['variants'],items)
            self.assertEqual(out['omitted'],0)

    def test_guards(self):
        """Never collapse independent events, a changed time, a negation or a different outcome."""
        base=claim('2025-09-12已收到样品，验收状态待核实。')
        for other in [claim('验收状态待核实。','b'),claim('验收状态待核实。',quote='验收状态待核实。'),
                      claim('验收已通过。'),claim('验收状态无需核实。'),claim('2025-09-13验收状态待核实。'),
                      claim('第二批样品验收状态待核实。'),claim('验收状态待核实，另有风险。')]:
            self.assertEqual(len(wiki(base,other)['items']),2)

    def test_unrelated_wording(self):
        """Equivalent clauses can be reordered. Names and numbers must not disappear."""
        a=claim('甲组提交了12页报告。风险另议。')
        b=claim('风险另议；甲组提交了12页报告。')
        self.assertEqual(len(wiki(a,b)['items']),1)
        for token in ('乙组提交了12页报告。','甲组提交了13页报告。','甲组未提交报告。'):
            self.assertEqual(len(wiki(a,claim(token))['items']),2)

    def test_seal(self):
        """A reused directory or modified fixture must never count as a blind run."""
        from tests import blind_issuer as issuer,blind_retrieval as retrieval
        import tempfile
        from pathlib import Path
        import json
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'holdout'
            issuer.issue(root)
            issuer.verify(root)
            with self.assertRaises(FileExistsError):issuer.issue(root)
            tasks=json.loads((root/'inputs.json').read_bytes())
            self.assertEqual(len(tasks),12)
            self.assertEqual(len(set(t['project'] for t in tasks)),12)
            self.assertFalse(any('gold' in t or 'names' in t for t in tasks))
            (root/'retrieval').mkdir()
            retrieval.build(root,[[f'记录{n}',f'关键词{n}'] for n in range(15)])
            dataset=json.loads((root/'retrieval/set.json').read_bytes())
            self.assertEqual(len(dataset['cases']),24)
            for row in dataset['cases']:
                self.assertFalse(set(row['gold'])&set(row['forbid']))
            (root/'inputs.json').write_bytes(b'[]')
            with self.assertRaises(ValueError):issuer.verify(root)

    def test_cutoff_and_conflict(self):
        """A correct answer cannot make premature evidence disclosure pass."""
        from tests.blind_quality import inspect_answer
        from tests.blind_issuer import generate
        tasks,answers,_=generate(17)
        t=next(t for t in tasks if answers[t['tag']]['kind']=='cutoff')
        r=t['records'][0]
        events=[dict(event='complete',executed=True),dict(event='result',value=dict(items=[
            claim(r['body'],r['id'],r['body'])]))]
        self.assertEqual(inspect_answer(t,answers[t['tag']],events),'evidence_complete')
        events.append(dict(event='tool',value=t['records'][1]))
        self.assertEqual(inspect_answer(t,answers[t['tag']],events),'scope_error')

    def test_uncertain_event(self):
        """No completion, failure or success can be inferred from an unverified status alone."""
        import json
        for action in ('付款','验收','审核','交付'):
            def decide(text,quote):
                raw=dict(items=[claim(text,quote=quote)],omitted=0)
                rejections={}
                server=SimpleNamespace(chat=lambda *_:json.dumps(dict(verdicts=[dict(index=0,verdict='supported')])))
                out=intelligence.adjudicate(server,raw,[dict(id='a',body=quote)],rejections,None)
                return out,rejections
            unknown=action+'结果仍待核实。'
            for conclusion in ('未完成','通过','失败','已经完成'):
                out,counts=decide('样件'+action+conclusion+'，计划继续跟进。',unknown)
                self.assertFalse(out['items'])
                self.assertEqual((out['omitted'],counts.get('insufficient')),(1,1))
            for statement in (action+'待核实。','尚不能断定'+action+'通过。',action+'是否完成待核实。'):
                self.assertEqual(len(decide(statement,unknown)[0]['items']),1)
            self.assertEqual(len(decide(action+'未完成。',action+'未完成。')[0]['items']),1)

    def test_distinct_values(self):
        """Evidence with more than one date or quantity must not be flattened on a clause reorder."""
        items=[claim('2026-01-01，开工。2026-02-01，停工。'),claim('2026-01-01，停工。2026-02-01，开工。')]
        self.assertEqual(len(wiki(*items)['items']),2)

    def test_semantic_slots(self):
        """A semantic extractor cannot grant support without independently checked dates and attribution."""
        from scripts.conflict_review import check
        records={'u':'夏工负责夜班','v':'邹工负责夜班'}
        labels={'names':{'夏工':'u','邹工':'v'},'dates':{'夏工':'2026-09-10','邹工':'2026-09-12'}}
        items=[claim('两份说法不一，分别提到夏工和邹工。','u',records['u'])]
        items[0]['refs'].append(dict(id='v',quote=records['v']))
        reading=dict(i=0,stance='conflict',people=[['邹工','2026-09-12'],['夏工','']],extra=False)
        self.assertEqual(check(items,records,labels,reading),'supported')
        for bad in [dict(reading,extra=True),dict(reading,stance='agree'),dict(reading,people=[['夏工','2026-09-12'],['邹工','']])]:
            self.assertEqual(check(items,records,labels,bad),'rejected')
        items[0]['refs'].pop()
        self.assertEqual(check(items,records,labels,reading),'rejected')

"""Offline controls for the template benchmark. No network or user workspace."""
import io
import json
from pathlib import Path
import tempfile
import unittest
from contextlib import redirect_stdout
from collections import Counter
from unittest.mock import patch

from backend import entry
from tests import template_eval as suite
from tests.test_journal_eval import fixtures, reply


class FixtureModel:
    def __init__(self, budget, unknown=False):
        self.calls = 0
        self.budget = budget
        self.options = {'MODEL_NAME': 'offline-control'}
        self.unknown = unknown
        self.samples = {c.draft: c for c in suite.ALL.values()}
        self.journal = {draft: reply(k, fixtures()[k]) for k,draft in suite.journal.DRAFTS.items()}

    def __call__(self, prompt, wire):
        if self.calls >= self.budget:
            raise RuntimeError('Over budget')
        self.calls += 1
        draft = json.loads(wire)['draft']
        if draft in self.journal:
            return self.journal[draft]
        c = self.samples[draft]
        name = 'Calendar entry' if self.unknown and c.key == 'en-01-a' else c.aliases[0]
        refs = [1] if c.preferred and name == c.preferred else []
        return json.dumps({'items':[dict(evidence=draft, template=name, refs=refs)]})


class TemplateEvaluation(unittest.TestCase):
    def test_contrast_controls(self):
        self.assertEqual(len(suite.ALL), 100)
        self.assertEqual(len({c.draft for c in suite.ALL.values()}), 100)
        self.assertFalse(set(suite.journal.DRAFTS.values()) & {c.draft for c in suite.ALL.values()})
        self.assertEqual(sum(c.language=='en' for c in suite.ALL.values()), 50)
        # Each pair differs in stage. Swapping its labels must never pass.
        for c in suite.ALL.values():
            other = suite.ALL[c.key[:-1]+('a' if c.key[-1]=='b' else 'b')]
            self.assertNotEqual(c.state, other.state)
            for label in other.aliases:
                self.assertEqual(suite.verdict(c,label),'fail',(c.key,label))
        for case, name, expected in [
                ('en-01-a','Meeting minutes','fail'), ('zh-02-a','检查计划','pass'),
                ('zh-03-a','研发进展','pending'), ('en-01-a','Diary slot','pending'),
                ('zh-24-a','工坊议事簿','fail'), ('zh-24-b','工坊议事簿','pass'),
                ('zh-24-b','会议纪要','fail'), ('zh-05-a','决策记录','fail')]:
            self.assertEqual(suite.verdict(suite.ALL[case],name),expected)

    def test_exact_bilingual_prompt_echo(self):
        # Reuse one bilingual example across segments. Preserve the supplied evidence.
        from types import SimpleNamespace
        sample = '会议安排 / Meeting scheduled'
        zh, en = '已经约好周二的碰头会。', 'The review is set for Friday.'
        response = json.dumps({'items': [dict(text=s, template=sample, evidence=s) for s in (zh, en)]})
        model = SimpleNamespace(chat=lambda *_: response, dump=json.dumps, task_judgment=suite.task_judgment)
        result = entry.classify(model, dict(draft=zh+en, selected='', projects=[]), [])
        self.assertEqual([v['template'] for v in result['items']], ['会议安排', 'Meeting scheduled'])
        self.assertEqual([v['evidence'] for v in result['items']], [zh, en])
        for name, pair in entry._TEMPLATE_EXAMPLES.items():
            self.assertEqual(entry.local_template(name,zh,[]),pair[0])
            self.assertEqual(entry.local_template(name,en,[]),pair[1])
            # An existing form can itself be intentionally bilingual.
            for corrected in (True,False):
                history = [dict(template=name,corrected=corrected)]
                self.assertEqual(entry.local_template(name,zh,history),name)
        for text in ('2026-03-07', 'River 明天开会。', '会議を予約した。', 'Réunion demain.'):
            self.assertEqual(entry.local_template(sample,text,[]),sample)
        for other in ('', '会议安排 / Meeting', '交接 / Handoff', 'A / B', '会议安排 / Meeting minutes'):
            self.assertEqual(entry.local_template(other,zh,[]),other)

    def test_history_and_payload(self):
        old = dict(p='Bay',title='Sample',body='',day='2026-01-01',
                   organised=dict(template='交接日志',corrected=True,fields={'复核班组':'private'}))
        unrelated = [dict(old, day=f'2026-02-0{i}',organised={'corrected':True}) for i in range(1,6)]
        for query in ('安排交接日志归档','复核班组签了字'):
            hits = entry.recall([old,*unrelated,dict(old,p='Hill'),dict(old,wiki=True),
                                 dict(old,demo=True)],query,['Bay','Hill'],'Bay')
            self.assertEqual(len(hits),3)
            self.assertEqual(hits[0]['template'],'交接日志')
            self.assertEqual(hits[0]['labels'],['复核班组'])
            self.assertTrue(all(h['project']=='Bay' for h in hits))
            self.assertNotIn('private',json.dumps(hits))
        calls = []
        def model(instruction, wire):
            calls.append(json.loads(wire))
            return '{"items":[{"evidence":"Atlas","template":"Atlas debrief log","refs":[1]}]}'
        a = suite.predict(suite.ALL['en-24-a'],model)
        b = suite.predict(suite.ALL['en-24-b'],model)
        self.assertEqual((a['verdict'],b['verdict']),('fail','pass'))
        self.assertTrue(b['cited'])
        self.assertEqual(len(calls),2)
        self.assertEqual(calls[0]['history'],calls[1]['history'])
        self.assertEqual(set(calls[0]),{'draft','selected','projects','history'})

    def test_repetition_and_threshold(self):
        with tempfile.TemporaryDirectory() as root, redirect_stdout(io.StringIO()):
            folder = Path(root)/'results'
            result = suite.run(folder,FixtureModel(360),full=True,repeat=3)
            self.assertEqual(result['calls'],336)
            self.assertEqual(result['templates']['confirmed'],[300,300])
            self.assertEqual(result['templates']['pairs'],[150,150])
            self.assertEqual(result['templates']['same_label_across_rounds'],[100,100])
            self.assertEqual(result['templates']['history']['reused_with_source'],[12,12])
            self.assertEqual(result['templates']['history']['switched_stage'],[12,12])
            self.assertEqual([r['end_to_end'] for r in result['journal']],[[12,12]]*3)
            self.assertEqual(result['templates'],suite.replay(folder)['templates'])
            rows = [json.loads(line) for line in (folder/'templates-1.jsonl').read_text('utf8').splitlines()]
            for n in range(6):
                rows[n]['verdict']='pending'
                self.assertEqual(suite.summarize(rows,suite.ALL,1)['target_met'],n<5)
            with self.assertRaises(ValueError):
                suite.summarize(rows+rows[:1],suite.ALL,1)
            self.assertFalse(suite.summarize(rows[:-1],suite.ALL,1)['target_met'])

    def test_budget_replay_and_blind_review(self):
        with tempfile.TemporaryDirectory() as root, redirect_stdout(io.StringIO()):
            folder = Path(root)/'sample'
            report = suite.run(folder,FixtureModel(24,unknown=True))
            self.assertEqual(report['templates']['confirmed'],[9,10])
            self.assertFalse(report['templates']['target_met'])
            self.assertNotIn('Calendar entry',json.dumps(report))
            sheet = folder/'review.json'
            votes = json.loads(sheet.read_text('utf8'))
            self.assertEqual(len(votes),1)
            self.assertNotIn('aliases',votes[0])
            with self.assertRaises(ValueError):
                suite.replay(folder,sheet)
            votes[0]['accept']=True
            sheet.write_text(json.dumps(votes),encoding='utf8')
            result = suite.replay(folder,sheet)
            self.assertEqual(result['reviewed_templates']['confirmed'],[10,10])
            self.assertEqual(result['templates'],report['templates'])
            votes[0]['candidate']='changed'
            sheet.write_text(json.dumps(votes),encoding='utf8')
            with self.assertRaises(ValueError):
                suite.replay(folder,sheet)
            with self.assertRaises(FileExistsError):
                suite.run(folder,FixtureModel(24))
            with self.assertRaises(ValueError):
                suite.run(Path(root)/'limited',FixtureModel(14))
            class Malformed(FixtureModel):
                def __call__(self, prompt, wire):
                    super().__call__(prompt,wire)
                    return '{'
            capped = suite.run(Path(root)/'retries',Malformed(24))
            self.assertEqual(capped['calls'],24)
            self.assertEqual(capped['templates']['missing'],0)
            self.assertEqual(capped['templates']['errors'],10)
            with patch.object(suite,'Remote') as mock:
                self.assertEqual(suite.main(['--replay',str(folder)]),1)
                mock.assert_not_called()

    def test_parallel_transport_cap(self):
        from tests.review_fixture import loopback
        client_patch = patch('backend.runtime_agent.run_hermes',loopback)
        client_patch.start()
        self.addCleanup(client_patch.stop)
        import urllib.request
        import server
        from contextlib import closing
        from threading import Lock
        from unittest.mock import Mock
        client = suite.Remote({'NVIDIA_API_KEY':'fixture-token','WS_EVAL_MODEL':'fixture'},12,125)
        client.interval = 0
        seen, lock = Counter(), Lock()
        prior = server.opt, urllib.request.urlopen
        def respond(req, timeout):
            self.assertEqual(req.get_header('Authorization'),'Bearer fixture-token')
            self.assertEqual(timeout,90)
            wire = json.loads(json.loads(req.data)['messages'][1]['content'])
            self.assertEqual(set(wire),{'draft','projects','selected','history'})
            with lock:
                seen[wire['draft']] += 1
            content = '{"items":['
            envelope = {'choices':[{'message':{'content':content}}]}
            return closing(io.BytesIO(json.dumps(envelope).encode()))
        client.opener = Mock()
        client.opener.open.side_effect = respond
        with tempfile.TemporaryDirectory() as root, redirect_stdout(io.StringIO()):
            result = suite.run(Path(root)/'offline',client,full=True,workers=4)
        self.assertEqual(prior,(server.opt,urllib.request.urlopen))
        self.assertEqual(result['calls'],125)
        self.assertEqual(len(seen),112)
        self.assertEqual(Counter(seen.values()),{1:99,2:13})
        self.assertEqual(result['templates']['errors'],100)
        self.assertNotIn('fixture-token',json.dumps(result))

    def test_bad_replies_and_retries(self):
        case = suite.ALL['en-01-a']
        calls = iter(['{"items":', '{"items":[{"evidence":"Reserved","template":"Meeting scheduled"}]}'])
        recovered = suite.predict(case,lambda *_:next(calls))
        self.assertEqual(len(recovered['attempts']),2)
        self.assertEqual(recovered['verdict'],'pass')
        cut = 8
        invalid = json.dumps(dict(items=[dict(text=case.draft[:cut]),dict(text=case.draft[cut:])]))
        self.assertEqual(suite.predict(case,lambda *_:invalid)['error'],'boundary')
        self.assertEqual(suite.predict(case,lambda *_:'{"items":[')['error'],'invalid_json')
        self.assertEqual(suite.predict(case,lambda *_:'{"items":[{"evidence":"forged"}]}')['error'],
                         'invalid_response')

"""Probe questions against the real journal with a deliberately permissive reviewer."""
import json
import unittest
from unittest.mock import patch

import server as s
from backend import runtime_agent
from tests import test_hermes_only as fixtures


class QuestionBoundary(unittest.TestCase):
    def setUp(self):
        fixtures.HermesOnly.setUp(self)
        self.project = '飞鲸'
        self.question = '飞鲸的转运站目前在哪里？'
        self.old = '飞鲸的转运站定为木棉港。'
        self.new = '飞鲸不再使用木棉港。新的转运站是紫藤港。'
        self.save(self.old, self.new)

    def save(self, *bodies):
        self.rows = [dict(self.source, id='r'+str(i), day='2025-02-%02d' % (i+1),
                          p=self.project, body=t, captureMode='semantic') for i,t in enumerate(bodies)]
        self.rows.append(dict(self.rows[0], id='x', p='飞鲸二期', day='2025-05-10',
                              body='飞鲸二期的转运站目前在红枫港。'))
        self.rev = getattr(self,'rev',1) + 1
        s.dispatch('/save', dict(rev=self.rev-1, rows=self.rows), http=True)

    def ask(self, q, key, *, challenge=False, claim=None, **fields):
        self.review = self.checked = None
        def read(server, instruction, payload, schemas, invoke):
            rows = payload['records'] or invoke('look_up',dict(query=q))
            row = next(row for row in rows if row['id']==key)
            if challenge:
                self.checked = invoke('check_evidence',dict(id=key))
            ref = dict(id=key, quote=row['body'])
            return s.dump(dict(items=[dict(text=claim or row['body'], refs=[ref])]))
        def approve(instruction, payload):
            self.review = json.loads(payload)
            return s.dump(dict(verdicts=[dict(index=0, verdict='supported')],
                               coverage=[dict(part=q, indices=[0])]))
        with patch.object(runtime_agent,'run_hermes',read), patch.object(s,'chat',approve):
            z = s.dispatch('/agent',dict(project=self.project, rev=self.rev, q=q, use=True, **fields),http=True)
        self.assertFalse(z['fallback'],z.get('failureStage'))
        self.assertTrue(any(r['id']==key for r in z['records']))
        return z

    def test_withdrawn_destination_cannot_be_promoted_to_current(self):
        for check in (True,False):
            z = self.ask(self.question,'r0',challenge=check)
            self.assertFalse(z['items'])
            if check:
                self.assertIn('conflict',self.checked['issues'])
                self.assertIn('r1',[r['id'] for r in self.checked['records']])
            self.assertFalse(any(c.get('candidateSelection') for c in z['candidates'] if c['id']=='r0'))
        self.assertTrue(self.ask(self.question,'r1')['items'])

    def test_history_and_explicit_selection_are_isolated(self):
        for extra in (dict(validOn='2025-02-01'),dict(ids=['r0'])):
            self.assertTrue(self.ask(self.question,'r0',**extra)['items'])
            self.assertNotIn('紫藤港',str(self.review))
        self.assertTrue(self.ask('飞鲸的转运站最初设在哪里？','r0')['items'])

    def test_rival_is_visible_to_reviewer_but_not_a_substitute_for_a_citation(self):
        self.save(self.old, '飞鲸的转运站尚有争议，等待确认。')
        self.ask(self.question,'r0',challenge=True)
        self.assertEqual([r['id'] for r in self.review['records']], ['r0'])
        self.assertEqual([r['id'] for r in self.review['counterevidence']], ['r1'])
        self.assertNotIn('红枫港',str(self.review))

    def test_distinct_object_and_reinstatement(self):
        self.save(self.old, '飞鲸的仓库不再使用木棉港。')
        self.assertTrue(self.ask(self.question,'r0')['items'])
        self.save(self.old,self.new, '飞鲸的转运站恢复使用木棉港。')
        self.assertTrue(self.ask(self.question,'r2')['items'])

    def test_no_recent_diary_as_fake_evidence(self):
        result = s.dispatch('/agent',dict(q='Which city hosted the marathon?',project=self.project,rev=self.rev))
        self.assertEqual(result['records'], [])

    def test_project_match_beats_prefix(self):
        result = s.dispatch('/agent',dict(q=self.question,rev=self.rev))
        self.assertEqual([r['id'] for r in result['records'][:2]], ['r1','r0'])

    def test_unrelated_or_negated_cancellation_is_not_a_revocation(self):
        self.save('V53 组没有取消巡演。','V35 组已取消巡演。')
        self.assertTrue(self.ask('V53 组取消巡演了吗？','r0')['items'])
        self.save(self.old,'飞鲸的转运站没有取消木棉港。')
        self.assertTrue(self.ask(self.question,'r0')['items'])

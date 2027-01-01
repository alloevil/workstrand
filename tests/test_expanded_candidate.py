"""An opened, scoped original must remain selectable without preloading its tail."""
import unittest
from unittest.mock import patch

import server as s
from backend import runtime_agent
from tests import test_hermes_only


class ExpandedCandidate(unittest.TestCase):
    setUp = test_hermes_only.HermesOnly.setUp
    query = '灯塔何时复验？'
    fact = '灯塔将于周三复验。'

    def discover(self, length=1550, *, interrupt=False):
        note = dict(self.source, title='灯塔方案', body='甲' * length + '\n' + self.fact)
        other = dict(self.source, id='b', p='其他', body='私人记录')
        saved = s.update(dict(rows=[note, other], rev=1))
        request = dict(q=self.query, use=True, rev=saved['rev'], sag=True,
                       sagContext=True, sagJournal=False, sagMode='sag-fast')

        def read(server, instruction, payload, schemas, invoke):
            brief, = invoke('look_up', dict(query='灯塔'))
            self.assertTrue(brief['truncated'])
            self.assertNotIn(self.fact, brief['body'])
            opened, = invoke('open_record', dict(id=brief['id']))
            self.assertEqual(opened['truncated'], length > 14000)
            if interrupt:
                raise TimeoutError()
            return s.dump(dict(items=[], abstain=True))

        with patch.object(s, 'MODE', 'sag-fast'), patch.object(s, 'sag', return_value='灯塔'), \
                patch.object(runtime_agent, 'run_hermes', read):
            result = s.dispatch('/agent', request, http=True)
        self.assertEqual(result['items'], [])
        self.assertEqual(result['delivery'], 'candidates')
        self.assertNotIn('私人记录', str(result))
        card, = result['candidates']
        return card, result['revision']

    def confirmation(self, card, rev):
        self.assertIn('candidateSelection', card)
        return dict(q=self.query, project=card['p'], ids=[card['id']], rev=rev,
                    candidateSelection=card['candidateSelection'], use=True, previous=[])

    def test_confirmed_reader_must_open_the_original_again_before_citing_its_tail(self):
        card, rev = self.discover()
        self.assertIn(self.fact, card['body'])
        request = self.confirmation(card, rev)
        claim = dict(text=self.fact, refs=[dict(id='a', quote=self.fact)])

        def read(server, instruction, payload, schemas, invoke):
            brief, = payload['records']
            self.assertTrue(brief['truncated'])
            self.assertNotIn(self.fact, str(payload))
            opened, = invoke('open_record', dict(id=brief['id']))
            self.assertIn(self.fact, opened['body'])
            return s.dump(dict(items=[claim]))

        verdict = dict(verdicts=[dict(index=0, verdict='supported')],
                       coverage=[dict(part=self.query, indices=[0])])
        with patch.object(runtime_agent, 'run_hermes', read), patch.object(s, 'sag') as sag, \
                patch.object(s, 'chat', return_value=s.dump(verdict)) as review:
            result = s.dispatch('/agent', request, http=True)
            self.assertEqual(result['delivery'], 'answered')
            self.assertEqual(result['items'], [claim])
            with self.assertRaises(ValueError):
                s.dispatch('/agent', request, http=True)
            review.assert_called_once()
            sag.assert_not_called()

    def test_completed_expansion_does_not_authorize_unseen_quotes_in_the_next_turn(self):
        request = self.confirmation(*self.discover(interrupt=True))
        claim = dict(text=self.fact, refs=[dict(id='a', quote=self.fact)])
        with patch.object(runtime_agent, 'run_hermes', return_value=s.dump(dict(items=[claim]))), \
                patch.object(s, 'chat') as review:
            result = s.dispatch('/agent', request, http=True)
        self.assertFalse(result['items'])
        self.assertEqual(result['rejections'].get('quote'), 1)
        review.assert_not_called()

    def test_still_clipped_after_open_is_not_confirmable(self):
        card, _ = self.discover(length=14500)
        self.assertNotIn('candidateSelection', card)
        self.assertIn('truncated', card['issues'])

"""The draft reader must honor the same journal and effective facts as search."""
import unittest
from unittest.mock import patch

import server as s
from backend import entry
from tests import test_refactor as fx
from tests.test_core import stamp


class DraftScope(unittest.TestCase):
    state, accept, save = fx.Refactor.state, fx.Refactor.accept, fx.Refactor.save

    def setUp(self):
        fx.Refactor.setUp(self)
        self.config['DRAFT_MEMORY'] = True

    def history(self):
        args = dict(memory=True, rev=self.state()['rev'])
        names = ['星桥', '海桥']
        rows = entry.draft_history(s, args, names, '星桥')
        return entry.recall(rows, '林工', names, '星桥')

    def test_withdrawn_owner(self):
        owner, = self.accept(self.owner)
        self.assertIn('林工', str(self.history()))
        self.clock.return_value = stamp(9)
        self.accept(dict(retract=owner['id'], reason='记录失效'))
        before = self.state()
        history = self.history()
        self.assertNotIn('林工', str(history))
        self.assertNotIn('PRIVATE', str(history))
        self.assertIn('许工', str(history))
        self.assertIn('林工', before['rows'][0]['body'])
        self.assertEqual(self.state(), before)

    def test_handover_and_missing_predecessor(self):
        owner, = self.accept(self.owner)
        self.clock.return_value = stamp(9)
        self.accept(dict(self.owner, object='许工', quote='星桥改由许工负责',
                         valid_from='2026-04-09', replaces=owner['id'],
                         reason='交接', transition=True), key='n2')
        with patch.object(entry.facts, 'project_day', return_value='2026-04-08') as calendar:
            early = self.history()
            calendar.assert_called_once_with(s.opt, '星桥')
        self.assertIn('林工', str(early))
        self.assertNotIn('许工', str(early))
        with patch.object(entry.facts, 'project_day', return_value='2026-04-09'):
            later = self.history()
            self.assertNotIn('林工', str(later))
            self.assertIn('许工', str(later))
            self.clock.return_value = stamp(10)
            self.save([row for row in self.state()['rows'] if row['id'] != 'n'])
            self.assertNotIn('许工', str(self.history()))

    def test_corruption_before_or_during_preview(self):
        request = dict(version=2, draft='星桥例会', projects=['星桥'], memory=True, rev=1)

        def corrupt(*args):
            with s.db() as conn:
                conn.execute("UPDATE journal SET hash='broken' WHERE seq=1")
            return dict(items=[])

        with patch.object(entry, 'classify', side_effect=corrupt) as classify:
            with self.assertRaisesRegex(ValueError, 'integrity'):
                entry.suggest(s, request)
            with self.assertRaisesRegex(ValueError, 'integrity'):
                entry.suggest(s, request)
            self.assertEqual(classify.call_count, 1)
        self.assertEqual(entry.draft_history(s, dict(memory=False), ['星桥'], ''), [])

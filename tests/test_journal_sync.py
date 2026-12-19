"""Local-only integration of journal projections, the query lease and the save path."""
import importlib.util
from pathlib import Path
import sys
from unittest.mock import MagicMock, patch
import unittest

import server as s
from backend import facts, journal_mirror, journal_sync, work_memory
from tests.test_core import stamp
from tests import test_refactor


# Reuse the fixture without running its unrelated tests again.
class JournalCase(unittest.TestCase):
    save = test_refactor.Refactor.save
    accept = test_refactor.Refactor.accept
    state = test_refactor.Refactor.state

    def setUp(self):
        fresh = patch.object(s, 'JOURNAL', journal_sync.JournalSync(s))
        fresh.start()
        self.addCleanup(fresh.stop)
        test_refactor.Refactor.setUp(self)
        self.mirror = s.DATA / journal_mirror.DIRECTORY
        self.config.update(SAG_JOURNAL='1', PROJECT_TIMEZONES={'星桥':'+08:00'})
        self.day = '2026-04-08'
        self.calls = []
        self.roots = []
        for ctx in (patch.object(s, 'MODE', 'sag-text'),
                    patch.object(facts, 'project_day', side_effect=self.calendar),
                    patch.object(s, '_run_sag', side_effect=self.search)):
            ctx.start()
            self.addCleanup(ctx.stop)

    def calendar(self, opt, project, instant=None):
        return self.day if project == '星桥' else '2026-04-08'

    def search(self, query, content, root):
        self.roots.append(root)
        self.calls.append([p.read_text(encoding='utf8') for p in root.glob('*.md')])
        return 'local excerpt'

    def ask(self, path='/agent', **changes):
        request = dict(q='Who leads the trial?', sag=True, sagJournal=True,
                       sagMode=s.MODE, use=False, rev=self.state()['rev'])
        request.update(changes)
        return s.dispatch(path, request, http=True)

    def test_project_day_controls_current_journal(self):
        self.accept(dict(self.owner, valid_to='2026-04-09'), self.phase)
        for path in ('/ask','/agent'):
            for day, expected in [('2026-04-08',True),('2026-04-09',False)]:
                self.day = day
                self.assertIn('local excerpt', str(self.ask(path)))
                self.assertEqual('林工' in str(self.calls[-1]), expected)
        self.day = '2026-04-07'
        self.ask()
        self.assertNotIn('今天正式进入试用阶段', str(self.calls[-1]))

    def test_reject_unknown_filter_before_reading(self):
        for path in ('/ask','/agent'):
            with self.assertRaises(ValueError):
                self.ask(path, valid_on='2026-04-06')
        self.assertEqual(self.calls, [])

    def test_day_can_change_during_search_without_a_revision(self):
        self.accept(dict(self.owner,valid_to='2026-04-09'), self.phase)
        def midnight(*args):
            self.day = '2026-04-09'
            return self.search(*args)
        with patch.object(s,'_run_sag',side_effect=midnight):
            for path in ('/agent','/ask'):
                self.day = '2026-04-08'
                self.assertNotIn('local excerpt',str(self.ask(path)))
                self.assertIn('林工',str(self.calls[-1]))
                self.assertFalse(self.roots[-1].exists())

    def local_text(self):
        return '\n'.join(p.read_text(encoding='utf-8') for p in self.mirror.glob('*.md'))

    def enable(self):
        self.assertFalse(self.mirror.exists())
        self.config['SAG_JOURNAL_MIRROR'] = '1'
        s.setup()
        self.assertEqual(self.state()['sagMirror'], 'ready')
        self.assertFalse(self.calls)

    def tick(self):
        # Exercise one timeout or one real notification, without timing races.
        stop = MagicMock()
        stop.is_set.side_effect = [False, True]
        s.JOURNAL.run(stop, 0)

    def test_calendar_change_refreshes_mirror_and_live_facts(self):
        self.accept(dict(self.owner,valid_from='2026-04-09'), self.phase)
        self.enable()
        self.assertNotIn('林工', self.local_text())
        self.day = '2026-04-09'
        self.assertEqual(self.state()['sagMirror'], 'pending')
        self.tick()
        self.assertIn('林工', self.local_text())
        for scope in ({}, {'project':'星桥'}):
            session = work_memory.EvidenceSession(s,work_memory.Scope.parse(scope),None)
            self.assertIn('林工',str(session.effective))
            self.assertIn('林工',str(session.visible))

    def test_only_current_sources_and_no_unrequested_search(self):
        self.enable()
        before = self.state()['rows']
        self.save(before + [dict(before[0],id='future',day='2099-11-01',body='future text'),
                            dict(before[0],id='wiki',wiki=True,body='wiki text'),
                            dict(before[0],id='demo',demo=True,body='demo text')])
        self.assertTrue(s.JOURNAL.changed.is_set())
        self.tick()
        self.assertEqual(len(list(self.mirror.glob('*.md'))), 3)
        self.assertNotIn('text', self.local_text())
        for route in ('/agent','/ask'):
            for scope in (dict(start='2026-01-01'),dict(project='星桥'),dict(ids=[]),
                          dict(knownAt=stamp(8)),dict(validOn='2026-04-08'),dict(sag=False)):
                self.ask(route, **scope)
        self.assertFalse(self.calls)
        with self.assertRaisesRegex(ValueError, 'Journal session required'):
            s.sag('test')
        restricted = work_memory.EvidenceSession(s,work_memory.Scope.parse({'ids':[]}),None)
        with self.assertRaises(ValueError):
            s.sag('test', session=restricted)
        self.ask()
        self.assertEqual(len(self.calls),1)
        self.assertFalse(self.roots[0].exists())

    def test_committed_facts_and_missed_save_notification(self):
        self.enable()
        owner, _ = self.accept(self.owner, self.phase)
        self.tick()
        self.assertIn('林工', self.local_text())
        self.clock.return_value=stamp(9)
        self.accept(dict(retract=owner['id'], reason='correction'))
        self.assertTrue(s.JOURNAL.changed.is_set())
        self.tick()
        self.assertNotIn('林工',self.local_text())
        self.assertIn(self.phase['quote'],self.local_text())
        with patch.object(s.JOURNAL,'notify'):
            self.save([])
        self.assertFalse(s.JOURNAL.changed.is_set())
        self.assertEqual(self.state()['sagMirror'], 'pending')
        self.tick()
        self.assertEqual(self.local_text(),'')
        self.tick()
        self.ask()
        self.assertFalse(self.calls)

    def test_interrupted_mirror_never_breaks_save_or_uses_old_data(self):
        self.enable()
        obstruct = self.mirror/'unmanaged.md'
        obstruct.write_bytes(b'not owned')
        self.save([])
        self.tick()
        self.assertEqual(self.state()['rows'], [])
        self.assertEqual(self.state()['sagMirror'],'error')
        self.ask()
        self.assertFalse(self.calls)
        self.config['SAG_JOURNAL_MIRROR']='0'
        s.setup()
        self.assertEqual(self.state()['sagMirror'],'cleanup-error')
        self.assertEqual(obstruct.read_bytes(),b'not owned')
        obstruct.unlink()
        s.setup()
        self.assertFalse(self.mirror.exists())
        self.assertEqual(self.state()['sagMirror'],'off')

    def test_stale_search_and_latest_save_do_not_deadlock(self):
        self.enable()
        def replace(*args):
            self.save([])
            return 'no longer valid'
        with patch.object(s,'_run_sag',side_effect=replace):
            self.assertNotIn('no longer valid',str(self.ask()))
        self.tick()
        self.assertEqual(self.local_text(),'')

    def test_worker_and_optional_transport(self):
        self.enable()
        with patch.object(journal_sync, 'Thread') as start:
            s.JOURNAL.start()
            start.return_value.start.assert_called_once_with()
        with patch.object(s.JOURNAL,'current',side_effect=ValueError('bad zone')):
            self.assertEqual(self.state()['sagMirror'],'error')
            self.tick()
        self.tick()
        self.assertEqual(self.state()['sagMirror'],'ready')
        optional = {k:MagicMock() for k in ('fastapi','fastapi.responses','starlette.concurrency',
                                             'apscheduler.schedulers.background','uvicorn')}
        spec = importlib.util.spec_from_file_location('standin',Path(s.__file__).parent/'backend'/'enhanced.py')
        module = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules,optional):
            spec.loader.exec_module(module)
        host = MagicMock()
        host.intel.enabled.return_value = False
        with patch.object(module,'create_app'), patch.object(module, 'threading'), patch.dict(module.os.environ,{},clear=True):
            module.launch(host)
        host.JOURNAL.start.assert_called_once_with()

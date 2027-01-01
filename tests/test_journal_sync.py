"""Local-only integration of journal projections, the query lease and the save path."""
from contextlib import contextmanager
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import MagicMock, patch
import unittest

import server as s
from backend import facts, journal_mirror, journal_sync, work_memory
from tests.test_core import note, stamp
from tests import test_refactor


class IndexedCLI:
    """Snapshot files at add time. Unregistered directories cannot answer a query."""
    def __init__(self, search):
        self.search = search
        self.commands = []
        self.registered = {}
        self.on_command = None

    def __call__(self, args, *, cwd, **kwargs):
        pos = 2 if args[0] == 'node' else 1
        op = args[pos] if args[pos] in ('check','add','remove') else 'query'
        root = Path(args[-1] if op == 'query' else args[pos+1])
        self.commands.append((op, root, list(root.iterdir())))
        if root != Path(cwd) or not root.is_absolute() or kwargs.get('shell'):
            raise ValueError('Unexpected execution context')
        if op == 'query':
            if root not in self.registered:
                raise ValueError('Unregistered')
            return self.search(args, cwd=cwd, **kwargs)
        if '--json' not in args:
            raise ValueError('Structured command expected')
        body = dict(path=str(root))
        code = 0
        if op == 'add':
            self.registered[root] = [p.read_text(encoding='utf8') for p in root.glob('*.md')]
        elif op == 'remove':
            del self.registered[root]
        else:
            docs = self.registered.get(root, [])
            code = 0 if docs else 1
            body.update(coverage='included' if docs else 'none', enabled=True,
                        roots=[dict(path=str(root))] if docs else [],
                        index_ready=bool(docs), indexed_files=len(docs))
        if self.on_command:
            code = self.on_command(op, body, code)
        return subprocess.CompletedProcess(args, code, json.dumps(body), '')


# Reuse the fixture without running its unrelated tests again.
class JournalFixture(unittest.TestCase):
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
        self.cli = IndexedCLI(self.search)
        for ctx in (patch.object(s, 'MODE', 'sag-text'),
                    patch.object(facts, 'project_day', side_effect=self.calendar),
                    patch.object(s.shutil, 'which', return_value='sag.exe'),
                    patch.object(s.subprocess, 'run', side_effect=self.cli)):
            ctx.start()
            self.addCleanup(ctx.stop)

    def calendar(self, opt, project, instant=None):
        return self.day if project == '星桥' else '2026-04-08'

    def search(self, args, *, cwd, **kwargs):
        root = Path(cwd)
        self.roots.append(root)
        self.calls.append(self.cli.registered[root])
        return subprocess.CompletedProcess(args, 0, 'local excerpt', '')

    def ask(self, path='/agent', **changes):
        request = dict(q='Who leads the trial?', sag=True, sagJournal=True, sagIndex=True,
                       sagMode=s.MODE, use=False, rev=self.state()['rev'])
        request.update(changes)
        return s.dispatch(path, request, http=True)


class JournalIndexCase(JournalFixture):
    def sequence(self):
        return [op for op, _, _ in self.cli.commands]

    def test_cli_extended_paths_must_match_the_exact_owned_folder(self):
        from pathlib import PureWindowsPath
        index = journal_sync.Index(lambda: ['sag'])
        for plain,extended in [(r'C:\测试\工作目录',r'\\?\C:\测试\工作目录'),
                               (r'\\server\share\目录',r'\\?\UNC\server\share\目录')]:
            index.root = PureWindowsPath(plain)
            with self.subTest(path=plain):
                self.assertTrue(index._matches(extended))
                self.assertTrue(index._matches(plain))
                self.assertFalse(index._matches(extended + '2'))
                self.assertFalse(index._matches(extended + r'\sub'))
                self.assertFalse(index._matches(extended + r'\..\目录'))
                self.assertFalse(index._matches(r'\\.\C:\测试\工作目录'))
                self.assertFalse(index._matches(None))

    def test_index_uses_one_isolated_service_directory_for_all_operations(self):
        self.save([dict(note(), body='isolated snapshot')])
        for directory in (str(s.DATA / '隔离 service'), 'relative-sag-root'):
            s.subprocess.run.reset_mock()
            self.cli.commands.clear()
            with patch.dict(journal_sync.os.environ, SAG_DATA_DIR=directory, MODEL_KEY='synthetic-secret'):
                self.assertIn('local excerpt', str(self.ask()))
            self.assertEqual(self.sequence(), ['check','add','check','query','check','remove','check'])
            for call in s.subprocess.run.call_args_list:
                env = call.kwargs['env']
                self.assertEqual(env.get('SAG_DATA_DIR'),str(Path(directory).absolute()))
                self.assertNotIn('MODEL_KEY',env)

    def test_each_question_registers_only_its_current_projection(self):
        for mirror in ('0', '1'):
            self.config['SAG_JOURNAL_MIRROR'] = mirror
            self.save([dict(note(), body='initial version')])
            s.JOURNAL.sync()
            self.assertEqual(self.sequence(), [])
            for path, body in (('/agent','initial version'), ('/ask','corrected version')):
                if path == '/ask':
                    self.save([dict(note(), body=body)])
                self.assertIn('local excerpt', str(self.ask(path)))
                self.assertIn(body, self.calls[-1][0])
                self.assertEqual(self.sequence(), ['check','add','check','query','check','remove','check'])
                root = self.roots[-1]
                self.assertEqual(len(self.roots), len(set(self.roots)))
                self.assertFalse(root.exists())
                self.assertEqual(self.cli.commands[0][2], [])
                self.assertTrue(all(folder == root for _, folder, _ in self.cli.commands))
                self.assertNotIn(root, [s.ROOT, s.DATA, self.mirror])
                self.assertEqual(self.cli.registered, {})
                self.cli.commands.clear()
            self.save([])
            self.ask()
            self.assertEqual(self.sequence(), [])

    def test_consent_is_explicit_for_both_routes(self):
        for path in ('/ask', '/agent'):
            with self.assertRaises(ValueError):
                s.dispatch(path, dict(q='trial', sag=True, sagIndex=True,
                                      sagJournal=True, sagMode=s.MODE), http=True)
            for extra in ({}, dict(sagIndex=1), dict(sagIndex=False), dict(sagIndex='true')):
                with self.assertRaises(ValueError):
                    s.dispatch(path, dict(q='trial', rev=self.state()['rev'], sag=True,
                                          sagJournal=True, sagMode=s.MODE, **extra), http=True)
        session = work_memory.EvidenceSession(s, work_memory.Scope.parse({}), None)
        with self.assertRaises(ValueError):
            s.sag('test', session=session)
        self.assertIn('error', self.ask('/ask', q='   '))
        self.assertEqual(self.sequence(), [])

    def test_incomplete_status_cannot_authorize_an_add(self):
        for key in ('enabled', 'indexed_files', 'index_ready'):
            def incomplete(op, body, code):
                body.pop(key, None)
                return code
            self.cli.on_command = incomplete
            self.assertIn('error', self.ask('/ask'))
            self.assertEqual(self.sequence(), ['check'])
            self.cli.commands.clear()

    def test_existing_coverage_or_untrusted_preflight_stops_before_writing(self):
        for mirror in ('0','1'):
            self.config['SAG_JOURNAL_MIRROR'] = mirror
            for values in (dict(coverage='included'), dict(coverage='partial'), dict(coverage='excluded'),
                           dict(enabled=False), dict(indexed_files=1), dict(index_ready=True),
                           dict(roots=['other']), dict(path='elsewhere'), dict(roots=None)):
                with self.subTest(mirror=mirror, values=values):
                    self.cli.on_command = lambda op, body, code: body.update(values) or code
                    self.assertIn('error', self.ask('/ask'))
                    self.assertEqual(self.sequence(), ['check'])
                    _, root, entries = self.cli.commands.pop()
                    self.assertFalse(root.exists())
                    self.assertEqual(entries, [])

    def test_directory_identity_change_blocks_writes(self):
        # Substitute a different empty directory during the first check. It is
        # not our disposable directory and must not be populated or removed.
        for mirror in ('0','1'):
            self.config['SAG_JOURNAL_MIRROR'] = mirror
            def replace(op, body, code):
                root = Path(body['path'])
                root.rename(root.with_name(root.name+'-moved'))
                root.mkdir()
                return code
            self.cli.on_command = replace
            self.assertIn('error', self.ask('/ask'))
            self.assertEqual(self.sequence(), ['check'])
            _, root, _ = self.cli.commands.pop()
            original = root.with_name(root.name+'-moved')
            try:
                self.assertTrue(root.is_dir())
                self.assertEqual(list(root.iterdir()), [])
                self.assertEqual(list(original.iterdir()), [])
            finally:
                for path in (root,original):
                    if path.is_dir():
                        path.rmdir()

    def test_query_error_text_is_never_a_match(self):
        with patch.object(self.cli, 'search', return_value=subprocess.CompletedProcess(
                [], 1, 'private diagnostic', '')):
            result = self.ask()
        self.assertEqual(result['sagText'], '')
        self.assertNotIn('private diagnostic', str(result))
        self.assertIn('SAG unavailable', str(result['steps']))
        self.assertEqual(self.cli.registered, {})

    def test_busy_mirror_file_can_be_recovered_on_next_sync(self):
        self.config['SAG_JOURNAL_MIRROR'] = '1'
        rename = Path.rename
        def busy(path, target):
            if path.parent.name.startswith('query-'):
                raise PermissionError('busy file')
            return rename(path, target)
        with patch.object(Path, 'rename', busy):
            self.assertIn('error', self.ask('/ask'))
        self.assertEqual(self.cli.registered, {})
        s.JOURNAL.sync()
        self.assertEqual(self.state()['sagMirror'], 'ready')
        self.assertFalse(list(self.mirror.glob('query-*')))
        self.assertIn('local excerpt', str(self.ask('/ask')))

    def test_add_may_have_registered_even_on_failure(self):
        for failure in ('timeout','denied','wrong path','error'):
            def interrupt(op, body, code):
                if op == 'add':
                    if failure == 'timeout':
                        raise subprocess.TimeoutExpired('add', 1)
                    if failure == 'denied':
                        body.update(cli_authorized=False)
                    if failure == 'wrong path':
                        body.update(path='different')
                    if failure == 'error':
                        return 2
                return code
            self.cli.on_command = interrupt
            self.assertIn('error', self.ask('/ask'))
            self.assertEqual(self.sequence(), ['check','add','check','remove','check'])
            self.assertEqual(self.cli.registered, {})
            self.cli.commands.clear()

    def test_search_requires_complete_ready_index(self):
        for values in (dict(index_ready=False), dict(enabled=False), dict(indexed_files=1),
                       dict(indexed_files=True), dict(indexed_files=0), dict(indexed_files=4)):
            def alter(op, body, code):
                if len(self.cli.commands) == 3:
                    body.update(values)
                return code
            self.cli.on_command = alter
            self.assertEqual(self.ask()['sagText'], '')
            self.assertEqual(self.sequence(), ['check','add','check','check','remove','check'])
            self.cli.commands.clear()

    def test_project_day_is_rechecked_between_cli_operations(self):
        for step, expected in [(1, ['check']), (2, ['check','add','check','check','remove','check'])]:
            self.day = '2026-04-08'
            def midnight(op, body, code):
                if len(self.cli.commands) == step:
                    self.day = '2026-04-09'
                return code
            self.cli.on_command = midnight
            self.assertIn('error', self.ask('/ask'))
            self.assertEqual(self.sequence(), expected)
            self.cli.commands.clear()

    def test_ambiguous_root_is_never_removed(self):
        for kind in ('parent','child','multiple','missing'):
            def moved(op, body, code):
                if op == 'check' and body['roots']:
                    path = Path(body['path'])
                    body['roots'] = {'parent':[str(path.parent)], 'child':[str(path/'inner')],
                                     'multiple':[str(path),str(path.parent)], 'missing':[]}[kind]
                return code
            self.cli.on_command = moved
            result = self.ask()
            self.assertTrue(result['sagCleanupUnconfirmed'])
            self.assertEqual(self.sequence(), ['check','add','check','check'])
            self.cli.commands.clear()

    def test_uncertain_cleanup_discards_excerpts_and_warns(self):
        for route, use in [('/agent',False), ('/ask',False), ('/ask',True)]:
            for fault in ('before removal','remove','after removal'):
                def fail(op, body, code):
                    if len(self.cli.commands) == {'before removal':5, 'remove':6, 'after removal':7}[fault]:
                        raise TimeoutError('sensitive diagnostic')
                    return code
                self.cli.on_command = fail
                result = self.ask(route, use=use, sagContext=True, lang='en', q='星桥')
                self.assertTrue(result['sagCleanupUnconfirmed'])
                self.assertNotIn('local excerpt', str(result))
                self.assertNotIn('sensitive diagnostic', str(result))
                if route == '/agent':
                    self.assertTrue(result['records'])
                    self.assertEqual(result['sagText'], '')
                else:
                    self.assertIn('knowledge base', result['error'])
                self.assertFalse(self.roots[-1].exists())
                self.cli.commands.clear()

    def test_cleanup_warning_survives_directory_error_and_revision_change(self):
        files = s.JOURNAL.files
        @contextmanager
        def failed_exit(*args):
            try:
                with files(*args) as root:
                    yield root
            finally:
                raise PermissionError('temporary folder still in use')

        def fail(op, body, code):
            if op == 'remove':
                self.save([])
                raise TimeoutError()
            return code
        self.cli.on_command = fail
        self.config.update(MODEL_NAME='offline', MODEL_URL='offline')
        with patch.object(s.JOURNAL, 'files', failed_exit), patch.object(s.intel,'run_reader') as reader:
            result = self.ask(q='星桥', use=True, sagContext=True)
        reader.assert_not_called()
        self.assertTrue(result['sagCleanupUnconfirmed'])
        self.assertEqual(result['records'], [])
        self.assertNotIn('林工', str(result))

    def test_uncertain_removal_keeps_local_sources_without_calling_reader(self):
        self.config.update(MODEL_NAME='offline', MODEL_URL='offline')
        self.cli.on_command = lambda op, body, code: 2 if op == 'remove' else code
        with patch.object(s.intel, 'run_reader') as reader:
            result = self.ask(q='星桥', use=True, sagContext=True)
        reader.assert_not_called()
        self.assertTrue(result['sagCleanupUnconfirmed'])
        self.assertTrue(result['records'])
        self.assertNotIn('local excerpt', str(result))

    def test_registration_expiry_does_not_start_removal(self):
        with patch.object(journal_sync, 'monotonic', side_effect=[0, 1, 70]):
            result = self.ask('/ask')
        self.assertIn('error', result)
        self.assertEqual(self.sequence(), ['check'])

    def test_node_wrapper_is_pinned_and_cannot_be_a_batch_script(self):
        self.config['SAG_JS'] = str(Path(__file__).resolve())
        with patch.object(s.shutil, 'which', side_effect=['sag.cmd', 'node.bat']):
            self.assertIn('error', self.ask('/ask'))
        self.assertEqual(self.sequence(), [])
        with patch.object(s.shutil, 'which', side_effect=['sag.cmd', 'node']):
            self.assertIn('local excerpt', str(self.ask()))
        self.assertEqual(self.cli.registered, {})


class JournalCase(JournalFixture):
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
        def midnight(*args, **kwargs):
            self.day = '2026-04-09'
            return self.search(*args, **kwargs)
        with patch.object(self.cli,'search',side_effect=midnight):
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
        self.assertEqual(self.cli.commands, [])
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
        def replace(*args, **kwargs):
            self.save([])
            return subprocess.CompletedProcess(args[0], 0, 'no longer valid', '')
        with patch.object(self.cli,'search',side_effect=replace):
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

"""Maintain optional local SAG inputs. Only a user query can start SAG."""
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path, PureWindowsPath
import shutil
import subprocess
from tempfile import mkdtemp
from threading import Event, Lock, Thread
from time import monotonic

from . import facts, journal_mirror, memory_engine as mem, work_memory


class CleanupError(RuntimeError):
    """The SAG service may still have an index for the disposable folder."""


class Index:
    """One query, one previously uncovered directory, one pinned CLI."""

    def __init__(self, command, *, remaining=None):
        self.command = command
        self.remaining = remaining
        self.cleanup_unconfirmed = False

    def preflight(self, directory, count):
        self.directory = directory
        self.root = directory.root
        self.count = count
        self.argv = self.command()
        names = ('PATH', 'SYSTEMROOT', 'WINDIR', 'PATHEXT', 'HOME', 'USERPROFILE',
                 'APPDATA', 'LOCALAPPDATA', 'LANG', 'LC_ALL', 'TMP', 'TEMP', 'TMPDIR',
                 'NODE_EXTRA_CA_CERTS', 'SSL_CERT_FILE')
        self.env = {k: os.environ[k] for k in names if k in os.environ}
        # SAG chooses its service by data directory. Resolve it before
        # switching to the disposable journal folder and pin it for cleanup.
        if data_dir := os.environ.get('SAG_DATA_DIR'):
            self.env['SAG_DATA_DIR'] = os.path.abspath(data_dir)
        # Reserve three bounded service calls for cleanup even after a timeout.
        self.deadline = monotonic() + 60
        self._uncovered()
        if any(self.root.iterdir()):
            raise ValueError('Expected empty journal query directory')

    def run(self, args, *, cleanup=False):
        self.directory.verify()
        timeout = 5 if cleanup else self.deadline - monotonic()
        if not cleanup and self.remaining is not None:
            timeout = min(timeout, self.remaining())
        if timeout <= 0:
            raise TimeoutError()
        if args[0] == 'add':
            self.cleanup_unconfirmed = True
        try:
            return subprocess.run(self.argv + args, cwd=self.root, env=self.env,
                                  stdin=subprocess.DEVNULL, capture_output=True,
                                  encoding='utf8', errors='replace', timeout=timeout)
        finally:
            self.directory.verify()

    def _matches(self, path):
        if not isinstance(path, str):
            return False
        if isinstance(self.root, PureWindowsPath):
            # Rust canonicalizes Windows paths using the extended-length
            # prefix. Compare only spellings of the exact directory we own.
            root = str(self.root)
            extended = '\\\\?\\' + ('UNC\\' + root[2:] if root.startswith('\\\\') else root)
            return PureWindowsPath(path) in (self.root, PureWindowsPath(extended))
        return Path(path) == self.root

    def _manage(self, action, *, cleanup=False):
        args = [action, str(self.root), '--json']
        if action == 'add':
            args += ['--timeout', '25']
        result = self.run(args, cleanup=cleanup)
        data = json.loads(result.stdout)
        if (not isinstance(data, dict) or not self._matches(data.get('path'))
                or result.returncode not in ((0, 1) if action == 'check' else (0,))):
            raise RuntimeError('Unconfirmed SAG index operation')
        return result.returncode, data

    def _uncovered(self, *, cleanup=False):
        code, data = self._manage('check', cleanup=cleanup)
        count = data.get('indexed_files')
        if (code != 1 or data.get('coverage') != 'none' or data.get('roots') != []
                or data.get('enabled') is not True or data.get('index_ready') is not False
                or type(count) is not int or count != 0):
            raise RuntimeError('Expected uncovered journal query directory')

    def _owned(self, *, cleanup=False):
        code, data = self._manage('check', cleanup=cleanup)
        roots = data.get('roots')
        if data.get('coverage') != 'included' or not isinstance(roots, list) or len(roots) != 1:
            raise RuntimeError('Ambiguous SAG coverage')
        root = roots[0]
        if not self._matches(root.get('path') if isinstance(root, dict) else root):
            raise RuntimeError('Unexpected SAG root')
        if not cleanup:
            count = data.get('indexed_files')
            if (code != 0 or data.get('enabled') is not True or data.get('index_ready') is not True
                    or type(count) is not int or count <= 0 or count != self.count):
                raise RuntimeError('Journal index is not ready')

    @contextmanager
    def registered(self):
        try:
            _, added = self._manage('add')
            if added.get('cli_authorized', True) is not True:
                raise RuntimeError('SAG access denied')
            self._owned()
            yield
        finally:
            # Even an interrupted add can leave the service indexing. Removing
            # a parent's subdirectory could change someone else's exclusions.
            if self.cleanup_unconfirmed:
                self._owned(cleanup=True)
                try:
                    self._manage('remove', cleanup=True)
                finally:
                    self._uncovered(cleanup=True)
                self.cleanup_unconfirmed = False


def documents(session):
    if not session.scope.full_project or session.scope.project is not None:
        raise ValueError('Unrestricted journal snapshot required')
    return {sha256(key.encode('utf-8')).hexdigest():
            "# {title}\n\n{p} · {day}\n\n{body}\n".format_map(row)
            for key, row in session.visible.items()
            if not session.notes[key].get('wiki') and row['day'] <= session.days[row['p']]}


class JournalSync:
    """Coalesce notifications without keeping a second queue of private text."""

    def __init__(self, server):
        self.server = server
        self.changed = Event()
        self.lock = Lock()
        self.ready = None
        self.failed = False

    def enabled(self):
        return (self.server.journal_search()
                and str(self.server.opt('SAG_JOURNAL_MIRROR')) == '1')

    def status(self, rev):
        if self.failed:
            return 'error' if self.enabled() else 'cleanup-error'
        if not self.enabled():
            return 'off'
        ready = self.ready
        if ready and ready[0] == rev:
            try:
                if self.current(ready[1]):
                    return 'ready'
            except ValueError:
                return 'error'
        return 'pending'

    def notify(self):
        if self.enabled():
            self.changed.set()

    def current(self, days):
        return all(facts.project_day(self.server.opt, project) == day
                   for project, day in days.items())

    def check(self, session):
        with self.server.db() as c:
            mem.check_revision(self.server, c, session.rev)
        if not self.current(session.days):
            self.notify()
            raise ValueError('Project day changed')

    def sync(self):
        # A committed revision is the durable work signal. Always rebuild
        # the expected set on startup, even after an interrupted notification.
        s = self.server
        with self.lock:
            self.ready = None
            try:
                if self.enabled():
                    session = work_memory.EvidenceSession(s, work_memory.Scope.parse({}), None)
                    docs = documents(session)
                    self.check(session)
                    journal_mirror.reconcile(s.DATA, docs)
                    self.check(session)
                    self.ready = session.rev, session.days
                else:
                    journal_mirror.reconcile(s.DATA, None)
                self.failed = False
            except Exception:
                # Never roll back a user save or expose paths and note content.
                self.failed = True

    def run(self, stop=None, interval=60):
        while True:
            wake = self.changed.wait(interval)
            if wake:
                self.changed.clear()
            if stop is not None and stop.is_set():
                return
            try:
                ready = self.ready
                if not wake and ready and self.current(ready[1]):
                    # Catch external commits and lost signals without loading every note.
                    with self.server.db() as c:
                        rev = c.execute('SELECT rev FROM app WHERE id=1').fetchone()[0]
                    if rev == ready[0]:
                        continue
            except Exception:
                # The normal sync path reports failures and retries on the next wake.
                pass
            self.sync()

    def start(self):
        if self.enabled():
            Thread(target=self.run, daemon=True).start()

    @contextmanager
    def files(self, session, index):
        docs = documents(session)

        def preflight(directory):
            self.check(session)
            if docs:
                index.preflight(directory, len(docs))
                self.check(session)

        if not self.enabled():
            root = Path(mkdtemp(prefix='workstrand-sag-'))
            directory = journal_mirror.QueryDirectory(root)
            try:
                preflight(directory)
                for n, text in enumerate(docs.values(), 1):
                    directory.verify()
                    with (root / f'{n:06d}.md').open('x', encoding='utf-8') as stream:
                        stream.write(text)
                self.check(session)
                yield root if docs else None
            finally:
                directory.verify()
                shutil.rmtree(root)
        else:
            # An earlier query or save may have won while we waited.
            with self.lock:
                self.check(session)
                try:
                    with journal_mirror.session_files(self.server.DATA, docs, preflight=preflight) as root:
                        self.check(session)
                        yield root if docs else None
                    self.ready = session.rev, session.days
                    self.failed = False
                except Exception:
                    self.notify()
                    raise
        self.check(session)

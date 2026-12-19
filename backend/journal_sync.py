"""Maintain optional local SAG inputs. Only a user query can start SAG."""
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Lock, Thread

from . import facts, journal_mirror, memory_engine as mem, work_memory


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
    def files(self, session):
        docs = documents(session)
        if not self.enabled():
            with TemporaryDirectory(prefix='workstrand-sag-') as folder:
                root = Path(folder)
                for n, text in enumerate(docs.values(), 1):
                    (root / f'{n:06d}.md').write_text(text, encoding='utf-8')
                self.check(session)
                yield root if docs else None
        else:
            # An earlier query or save may have won while we waited.
            with self.lock:
                self.check(session)
                try:
                    with journal_mirror.session_files(self.server.DATA, docs) as root:
                        self.check(session)
                        yield root if docs else None
                    self.ready = session.rev, session.days
                    self.failed = False
                except Exception:
                    self.notify()
                    raise
        self.check(session)

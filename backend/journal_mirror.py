"""Rebuildable, opt-in local Markdown copies of already projected journal text.

The caller serializes both operations, including the lifetime of session_files.
Only the current projection is authoritative. Never pass the mirror to the CLI.
"""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import shutil
import stat
import uuid


DIRECTORY = 'journal-mirror-v1'
MARKER = '.workstrand-journal.json'
FORMAT = 'workstrand-journal-v1'
LOCK = '.journal-mirror-v1.lock'
SIGNATURE = b'Workstrand journal mirror lock v1\n'


def _check(path, directory=False):
    """lstat also sees broken symlinks. On Windows reject junctions and other reparse points."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    if (getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or not (stat.S_ISDIR(info.st_mode) if directory else
                    stat.S_ISREG(info.st_mode) and info.st_nlink == 1)):
        raise ValueError('Unsafe journal mirror path')
    return True


class QueryDirectory:
    """Bind both the name and the directory identity before exposing it to the CLI."""
    def __init__(self, path):
        self.path = path
        self.identity = path.lstat()
        self.root = path.resolve(strict=True)

    def verify(self):
        if (not _check(self.path, directory=True) or self.path.resolve(strict=True) != self.root
                or not os.path.samestat(self.identity, self.path.lstat())):
            raise ValueError('Journal query directory changed')


def _encode(docs):
    result = {}
    for key, text in docs.items():
        if not re.fullmatch('[a-f0-9]{64}', key):
            raise ValueError('Invalid journal mirror identifier')
        result[key + '.md'] = text.encode('utf-8')
    return result


@contextmanager
def _locked(data):
    """Fail fast if another desktop process is using the same files.

    Leave the constant signature in place. Unlinking a lock while its handle
    is open can split the lock across two inodes. No journal data goes here.
    """
    if not _check(data, directory=True):
        raise FileNotFoundError('Missing data directory')
    path = data / LOCK
    exists = _check(path)
    if _check(data / DIRECTORY, directory=True) and not exists:
        raise ValueError('Unmanaged journal directory')
    with path.open('r+b' if exists else 'x+b') as lock:
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if exists:
            if lock.read(len(SIGNATURE) + 1) != SIGNATURE:
                raise ValueError('Unmanaged journal lock')
        else:
            lock.write(SIGNATURE)
            lock.flush()
        yield


def _metadata(state):
    return json.dumps(state, sort_keys=True).encode('ascii')


def _replace(root, state, name, body):
    # Only this nonce-named staging file is ours to recover after interruption.
    temp = root / state['stage']
    with temp.open('xb') as f:
        f.write(body)
    temp.replace(root / name)


def _inspect(root):
    if not _check(root / MARKER):
        raise ValueError('Unmanaged journal directory')
    state = json.loads((root / MARKER).read_bytes())
    if not (isinstance(state, dict) and set(state) == {'format','stage','lease','files'}
            and state['format'] == FORMAT and re.fullmatch(r'write-[a-f0-9]{32}', state['stage'])
            and re.fullmatch(r'lease-[a-f0-9]{32}', state['lease'])
            and isinstance(state['files'], list)
            and all(re.fullmatch(r'[a-f0-9]{64}\.md', f) for f in state['files'])):
        raise ValueError('Invalid journal mirror manifest')
    # The manifest owns one fixed-size lease. It alone names a disposable
    # query directory. A matching filename prefix is never proof of ownership.
    session = None
    lease = root / state['lease']
    if _check(lease):
        token = lease.read_bytes()
        if not re.fullmatch(rb'[a-f0-9]{32}', token):
            raise ValueError('Invalid journal session marker')
        session = 'query-' + token.decode('ascii')
    owned = set(state['files']) | {MARKER, state['stage'], state['lease'], session}
    present = set()
    for path in root.iterdir():
        if path.name not in owned:
            raise ValueError('Unexpected journal mirror entry')
        if _check(path, directory=path.name == session):
            present.add(path.name)
    return state, present, session


def _sync(data, files):
    root = data / DIRECTORY
    _check(data, directory=True)
    if not _check(root, directory=True):
        if files is None:
            return 0, None
        root.mkdir(mode=0o700)
        initial = dict(format=FORMAT, stage='write-' + uuid.uuid4().hex,
                       lease='lease-' + uuid.uuid4().hex, files=[])
        with (root / MARKER).open('xb') as marker:
            marker.write(_metadata(initial))
    state, present, session = _inspect(root)
    if state['stage'] in present:
        (root / state['stage']).unlink()
    # A crashed query may have left behind CLI indexes and partial files.
    # Discard its disposable directory, never import anything from it.
    if session in present:
        shutil.rmtree(root / session)
    if session is not None:
        (root / state['lease']).unlink()
    existing = present.intersection(state['files'])
    obsolete = existing.difference(files or {})
    for name in obsolete:
        (root / name).unlink()
    if files is None:
        (root / MARKER).unlink()
        root.rmdir()
        return len(obsolete), None
    names = sorted(files)
    if state['files'] != names:
        # Claim new names before writing. A crash can leave missing documents,
        # which we regenerate from the current projection on the next call.
        state['files'] = names
        _replace(root, state, MARKER, _metadata(state))
    changed = len(obsolete)
    for name, body in files.items():
        if name not in existing or (root / name).read_bytes() != body:
            _replace(root, state, name, body)
            changed += 1
    return changed, state


def reconcile(data: Path, docs):
    """Count added, rewritten and removed documents. None disables and clears our mirror."""
    if docs is None and (not _check(data, directory=True) or not _check(data / DIRECTORY, directory=True)):
        return 0
    files = None if docs is None else _encode(docs)
    with _locked(data):
        return _sync(data, files)[0]


@contextmanager
def session_files(data: Path, docs, *, preflight=None):
    """Move verified documents into an isolated one-query directory, without hard links."""
    files = _encode(docs)
    with _locked(data), _session(data, files, preflight) as folder:
        yield folder


@contextmanager
def _session(data, files, preflight):
    _, state = _sync(data, files)
    root = data / DIRECTORY
    token = uuid.uuid4().hex
    folder = root / ('query-' + token)
    if _check(folder, directory=True):
        raise ValueError('Journal session collision')
    lease = root / state['lease']
    _replace(root, state, state['lease'], token.encode('ascii'))
    marker = lease.lstat()
    folder.mkdir(mode=0o700)
    directory = QueryDirectory(folder)

    def verify_lease():
        try:
            directory.verify()
        except (ValueError, OSError, RuntimeError):
            # Do not authorize deletion of a replacement. Keep the lease
            # recoverable for ordinary failures while restoring files.
            if os.path.samestat(marker, lease.lstat()):
                lease.unlink()
            raise

    try:
        if preflight is not None:
            preflight(directory)
        for name in files:
            directory.verify()
            (root / name).rename(folder / name)
        yield folder
    finally:
        if _check(data, directory=True) and _check(root, directory=True):
            for name, body in files.items():
                verify_lease()
                path = folder / name
                try:
                    regular = _check(path)
                except ValueError:
                    # A CLI-created link or directory is disposable output.
                    continue
                if regular and path.read_bytes() == body and not _check(root / name):
                    path.rename(root / name)
        verify_lease()
        _sync(data, files)

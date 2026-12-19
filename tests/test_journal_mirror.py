"""Offline tests of projected Markdown storage. No external search process is used."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from backend import journal_mirror as mirror


A, B, C = ('a' * 64, 'b' * 64, 'c' * 64)
TEXT = '# 样本\n\nPilot · 2025-01-02\n\nLine one\r\nLine two\n'


class JournalMirror(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.data = Path(temp.name) / '日志 data'
        self.data.mkdir()
        self.root = self.data / mirror.DIRECTORY
        self.note = self.root / (A + '.md')
        self.docs = {A: TEXT, B: TEXT}

    def sync(self, docs):
        return mirror.reconcile(self.data, docs)

    def assertNotes(self, docs):
        self.assertEqual({p.name: p.read_bytes() for p in self.root.glob('*.md')},
                         {k + '.md': v.encode('utf-8') for k, v in docs.items()})

    def test_incremental_revisions_and_disable(self):
        self.assertEqual(self.sync(None), 0)
        self.assertEqual(list(self.data.iterdir()), [])
        self.assertEqual(self.sync(self.docs), 2)
        self.assertNotes(self.docs)
        with patch.object(mirror, '_replace', wraps=mirror._replace) as write:
            self.assertEqual(self.sync({B: TEXT, A: TEXT}), 0)
            write.assert_not_called()
            self.assertEqual(self.sync({B: TEXT, A: '[excluded]'}), 1)
            self.assertEqual([c.args[2] for c in write.call_args_list], [A + '.md'])
        self.assertNotes({A: '[excluded]', B: TEXT})
        self.assertEqual(self.sync({B: TEXT, C: TEXT}), 2)
        self.assertNotes({B: TEXT, C: TEXT})
        self.assertEqual(self.sync({}), 2)
        self.assertNotes({})
        self.sync({A: TEXT})
        self.assertEqual(self.sync(None), 1)
        self.assertFalse(self.root.exists())
        self.assertEqual(self.sync(None), 0)
        self.assertEqual((self.data / mirror.LOCK).read_bytes(), mirror.SIGNATURE)

    def test_each_session_has_only_verified_documents(self):
        self.sync(self.docs)
        self.note.write_bytes(b'invalid')
        with mirror.session_files(self.data, self.docs) as first:
            self.assertEqual(len(list(first.iterdir())), 2)
            source = first / self.note.name
            self.assertFalse(self.note.exists())
            self.assertEqual(source.stat().st_nlink, 1)
            self.assertEqual(source.read_bytes(), TEXT.encode('utf-8'))
            source.write_bytes(b'changed')
            (first / (B + '.md')).unlink()
            (first / '.index').mkdir()
            (first / '.index' / 'stale').write_bytes(b'old')
            (first / (C + '.md')).write_bytes(b'extra')
        self.assertFalse(first.exists())
        self.assertNotes(self.docs)
        with patch.object(mirror, '_replace', wraps=mirror._replace) as write:
            with self.assertRaises(TimeoutError), mirror.session_files(self.data, self.docs) as second:
                self.assertNotEqual(second, first)
                self.assertEqual({p.name for p in second.iterdir()}, {A + '.md', B + '.md'})
                raise TimeoutError()
            self.assertFalse(any(c.args[2].endswith('.md') for c in write.call_args_list))
        self.assertFalse(second.exists())
        self.assertNotes(self.docs)

    def test_repeated_queries_only_write_a_fixed_size_session_marker(self):
        for count in (1, 128):
            docs = {f'{i:064x}': TEXT for i in range(count)}
            self.sync(docs)
            with patch.object(mirror, '_replace', wraps=mirror._replace) as write:
                for _ in range(2):
                    with mirror.session_files(self.data, docs):
                        pass
                    write.assert_called_once()
                    self.assertNotEqual(write.call_args.args[2], mirror.MARKER)
                    self.assertEqual(len(write.call_args.args[3]), 32)
                    write.reset_mock()

    def test_failed_write_and_interrupted_cleanup_rebuild_from_current_input(self):
        self.sync(self.docs)
        with patch.object(Path, 'replace', side_effect=OSError('write failed')), self.assertRaises(OSError):
            self.sync({A: 'changed', B: TEXT})
        self.assertNotes(self.docs)
        self.assertEqual(self.sync({A: 'changed', B: TEXT}), 1)
        with patch.object(mirror.shutil, 'rmtree', side_effect=OSError('interrupted')), self.assertRaises(OSError):
            with mirror.session_files(self.data, self.docs) as folder:
                (folder / 'stale').write_bytes(b'old')
                (folder / self.note.name).unlink()
        self.assertTrue(folder.exists())
        self.sync({C: 'current'})
        self.assertFalse(folder.exists())
        self.assertNotes({C: 'current'})

    def test_collisions_do_not_grant_ownership(self):
        with self.assertRaises(ValueError):
            self.sync({'../outside': TEXT})
        self.root.mkdir()
        with self.assertRaises(ValueError):
            self.sync(None)
        self.root.rmdir()
        lock = self.data / mirror.LOCK
        lock.write_bytes(b'foreign')
        with self.assertRaises(ValueError):
            self.sync(self.docs)
        self.assertEqual(lock.read_bytes(), b'foreign')
        lock.unlink()
        self.sync(self.docs)
        extra = self.root / (C + '.md')
        extra.write_bytes(b'foreign')
        with self.assertRaises(ValueError):
            self.sync({C: TEXT})
        with self.assertRaises(ValueError):
            self.sync(None)
        self.assertEqual(extra.read_bytes(), b'foreign')
        extra.unlink()
        self.assertNotes(self.docs)
        stray = self.root / ('query-' + 'f' * 32)
        stray.mkdir()
        with self.assertRaises(ValueError):
            self.sync(None)
        self.assertTrue(stray.is_dir())
        stray.rmdir()
        marker = self.root / mirror.MARKER
        marker.write_bytes(b'{}')
        with self.assertRaises(ValueError):
            self.sync(None)
        marker.unlink()
        with self.assertRaises(ValueError):
            self.sync({})
        self.assertNotes(self.docs)

    def test_broken_session_marker_never_authorizes_cleanup(self):
        with mirror.session_files(self.data, self.docs) as folder:
            lease = next(self.root.glob('lease-*'))
            token = lease.read_bytes()
        lease.write_bytes(b'../outside')
        with self.assertRaises(ValueError):
            self.sync(None)
        self.assertNotes(self.docs)
        # Interruption between lease creation and directory creation.
        lease.write_bytes(token)
        self.assertFalse(folder.exists())
        self.assertEqual(self.sync(self.docs), 0)
        self.assertFalse(lease.exists())

    def test_links_and_directories_cannot_replace_documents(self):
        other = self.data / 'outside'
        other.write_bytes(b'untouched')
        self.sync(self.docs)
        self.note.unlink()
        os.link(other, self.note)
        with self.assertRaises(ValueError):
            self.sync(None)
        self.note.unlink()
        if os.name != 'nt':
            self.note.symlink_to(other)
            with self.assertRaises(ValueError):
                self.sync(self.docs)
            self.note.unlink()
        with mirror.session_files(self.data, self.docs) as folder:
            path = folder / self.note.name
            path.unlink()
            os.link(other, path)
            alt = folder / (B + '.md')
            alt.unlink()
            alt.mkdir()
        self.assertNotes(self.docs)
        self.assertEqual(other.read_bytes(), b'untouched')

    def test_second_process_cannot_claim_a_live_session(self):
        script = """
import sys
from pathlib import Path
from backend.journal_mirror import reconcile
for docs in (None, {}):
    try:
        reconcile(Path(sys.argv[1]), docs)
    except OSError:
        continue
    raise AssertionError('live session was not locked')
"""
        with mirror.session_files(self.data, self.docs) as folder:
            subprocess.run([sys.executable, '-B', '-c', script, str(self.data)],
                           check=True, timeout=15, cwd=Path(__file__).resolve().parents[1])
            self.assertEqual((folder / self.note.name).read_bytes(), TEXT.encode('utf-8'))
        self.assertEqual(self.sync(None), 2)

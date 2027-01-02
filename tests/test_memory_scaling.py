"""Exercise the index and event projection without a provider or a wall-clock budget."""
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from backend import capture, events, memory_engine as mem
from backend.capture import evidence


def note(key, body, day='2025-03-01', **extra):
    return dict(id=str(key), p='Desk', title='Log', day=day, body=body, **extra)


class WordIndex(unittest.TestCase):
    def connection(self):
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.execute('CREATE TABLE notes(id TEXT PRIMARY KEY, raw TEXT)')
        mem.setup(db, [])
        if not mem.has_fts(db):
            self.skipTest('SQLite built without FTS5')
        return db

    def test_bulk_insert_and_edit_scale_with_number_of_rows(self):
        def cost(n):
            db = self.connection()
            ticks = 0

            def progress():
                nonlocal ticks
                ticks += 1
                return 0

            old = [note(i, 'alpha') for i in range(n)]
            new = [note(i, 'beta') for i in range(n)]
            db.set_progress_handler(progress, 100)
            mem.changes(db, [], old)
            insert = ticks
            mem.changes(db, old, new)
            return insert, ticks - insert

        # Count SQLite VM instructions, independent of disk or runner speed.
        small, large = cost(256), cost(1024)
        for a, b in zip(small, large):
            self.assertLess(b, a * 7, (small, large))

    def test_replacement_deletion_demo_restore_and_index_rebuild(self):
        db = self.connection()
        old = [note('a', 'alpha'), note('b', 'beta'), note('c', 'gamma'), note('d', 'delta', demo=True)]
        new = [note('a', 'epsilon'), note('c', 'gamma', demo=True), note('d', 'delta')]

        def store(before, after, stamp):
            db.execute('DELETE FROM notes')
            db.executemany('INSERT INTO notes VALUES (?,?)', [(r['id'], mem.wire(r)) for r in after])
            mem.changes(db, before, after, ts=stamp)

        def matches(text):
            return sorted(i for i, in db.execute('SELECT id FROM words WHERE words MATCH ?', (text,)))

        t1 = '2025-03-02T00:00:00.000000+00:00'
        t2 = '2025-03-03T00:00:00.000000+00:00'
        store([], old, t1)
        self.assertEqual(matches('Log'), ['a', 'b', 'c'])
        store(old, new, t2)
        self.assertEqual(matches('alpha OR beta OR gamma'), [])
        self.assertEqual(matches('epsilon OR delta'), ['a', 'd'])
        before = mem.snapshot(db, t1)
        self.assertTrue(before['ok'])
        self.assertEqual(before['rows'], old)
        db.execute('DROP TABLE words')
        mem.setup(db, new)
        self.assertEqual(matches('Log'), ['a', 'd'])
        self.assertEqual(mem.snapshot(db, t1), before)
        store(new, old, '2025-03-04T00:00:00.000000+00:00')
        self.assertEqual(matches('Log'), ['a', 'b', 'c'])
        self.assertEqual(matches('epsilon OR delta'), [])
        self.assertTrue(mem.snapshot(db)['ok'])

    def test_rollbacks_and_same_ids_in_independent_databases(self):
        a, b = self.connection(), self.connection()
        first = [note('shared', 'alpha')]
        other = [note('shared', 'beta')]
        with a, b:
            mem.changes(a, [], first)
            mem.changes(b, [], other)
        with self.assertRaises(RuntimeError), a:
            mem.changes(a, first, other)
            raise RuntimeError('abort batch')
        self.assertEqual(a.execute("SELECT id FROM words WHERE words MATCH 'alpha'").fetchall(), [('shared',)])
        self.assertFalse(a.execute("SELECT id FROM words WHERE words MATCH 'beta'").fetchall())
        self.assertFalse(b.execute("SELECT id FROM words WHERE words MATCH 'alpha'").fetchall())
        self.assertEqual(b.execute("SELECT id FROM words WHERE words MATCH 'beta'").fetchall(), [('shared',)])
        self.assertEqual(a.execute('SELECT COUNT(*) FROM journal').fetchone()[0], 1)

    def test_missing_fts_keeps_history_and_can_rebuild(self):
        db = self.connection()
        first = [note(1, 'alpha')]
        second = [note(1, 'beta')]
        mem.changes(db, [], first)
        db.execute('DROP TABLE words')
        mem.changes(db, first, second)
        db.execute('INSERT INTO notes VALUES (?,?)', ('1', mem.wire(second[0])))
        self.assertTrue(mem.snapshot(db)['ok'])
        mem.setup(db, second)
        self.assertEqual(db.execute("SELECT id FROM words WHERE words MATCH 'beta'").fetchall(), [('1',)])
        self.assertFalse(db.execute("SELECT id FROM words WHERE words MATCH 'alpha'").fetchall())

    def test_reader_sees_committed_index_across_rollback_and_retry(self):
        first, second = [note('a', 'alpha')], [note('a', 'beta')]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'notes.db'
            with closing(sqlite3.connect(path)) as a, closing(sqlite3.connect(path, timeout=0)) as b:
                with a:
                    mem.setup(a, first)
                if not mem.has_fts(a):
                    self.skipTest('SQLite built without FTS5')
                with self.assertRaises(RuntimeError), a:
                    a.execute('BEGIN IMMEDIATE')
                    mem.changes(a, first, second)
                    self.assertEqual(b.execute("SELECT id FROM words WHERE words MATCH 'alpha'").fetchall(), [('a',)])
                    with self.assertRaises(sqlite3.OperationalError):
                        b.execute('BEGIN IMMEDIATE')
                    raise RuntimeError('interrupted write')
                with b:
                    b.execute('BEGIN IMMEDIATE')
                    mem.changes(b, first, second)
                    mem.changes(b, second, second)
                self.assertEqual(a.execute('SELECT id FROM words').fetchall(), [('a',)])
                self.assertEqual(a.execute("SELECT id FROM words WHERE words MATCH 'beta'").fetchall(), [('a',)])
                self.assertEqual(a.execute('SELECT COUNT(*) FROM journal').fetchone()[0], 2)


class EventProjection(unittest.TestCase):
    def test_neutral_sentences_are_not_parsed_repeatedly(self):
        row = note(1, '复核容器 ZT18，库位 72 号，温度正常。')
        with patch.object(events, 'parse', wraps=events.parse) as parse:
            self.assertEqual(list(evidence(row, {})), [])
            self.assertLessEqual(parse.call_count, 2)

    def test_neutral_rows_in_a_mixed_project_do_not_trigger_full_parsing(self):
        rows = [note(i, f'容器 {i} 温度正常') for i in range(100)]
        rows.append(note('wait', '等待陈工提供合同'))
        with patch.object(events, 'parse', wraps=events.parse) as parse:
            projected = mem.projected(rows, today='2025-03-01')
            self.assertIn('workStates', projected['wait'])
            self.assertLess(parse.call_count, 10)
        self.assertEqual(len(projected), len(rows))

    def test_projection_tracks_scope_cutoff_corrections_and_changed_content(self):
        quote = '待办：提交合同'
        start = note(1, quote, taskMode='legacy')
        end = note(2, '合同已提交', day='2025-03-02', taskMode='legacy')

        def closed(*rows, day='2025-03-03'):
            return mem.projected(rows, today=day)['1']['closed']

        self.assertEqual(closed(end, start), [quote])
        self.assertEqual(closed(start, end, day='2025-03-01'), [])
        self.assertEqual(closed(start, dict(end, p='Other')), [])
        self.assertEqual(closed(start, dict(end, body='合同尚未提交')), [])
        self.assertEqual(closed(start, dict(end, ignoredEvents=[end['body']])), [])
        self.assertEqual(closed(start, dict(end, decisions=[
            dict(quote=end['body'], version=1, state='withdrawn')])), [])
        self.assertEqual(closed(start), [])
        self.assertEqual(closed(start, end), [quote])

    def test_current_notes_retain_flows_risk_updates_and_qualified_events(self):
        records = [note(1, '等待陈工提供合同'), note(2, '风险：缺水'),
                   note(3, '缺水已解决', day='2025-03-02'), note(4, '听说合同已提交'),
                   note(5, '如果明天下雨就取消活动')]
        projected = mem.projected(records, today='2025-03-03')
        self.assertEqual(projected['1']['workStates']['等待陈工提供合同']['flow']['actor'], '陈工')
        self.assertEqual(projected['2']['workStates']['风险：缺水']['state'], 'resolved')
        self.assertEqual(projected['3']['eventStates'], {'缺水已解决': 'applied'})
        self.assertEqual(projected['4']['eventStates'], {'听说合同已提交': 'waiting'})
        self.assertEqual(projected['5']['eventStates'], {'如果明天下雨就取消活动': 'waiting'})

    def test_fast_projection_matches_full_replay_for_mixed_sources(self):
        bodies = [
            '仓库温度正常', '周报。风险：库存不足', '库存已补齐', '准备文档，明天提交清单',
            '等待陈工提供合同', '别名：小陈=陈工', '已收到小陈的合同', '据说合同已提交',
            'Report is on hold pending the file', 'file is available', 'file is still missing',
            'Waiting on Ann for the report', 'If approved, we will sign', 'TODO: review budget',
            'Planning. Risk: overflow', 'overflow resolved', '陈工答应明天给我合同',
            '权限申请因材料缺失暂停', '材料仍未到位', '听说交期改到明天', '待确认：合同已提交',
        ]
        records = [note(i, text, day=f'2025-03-{i:02}') for i, text in enumerate(bodies, 1)]
        records.extend([note('a', '合同已提交', taskMode='legacy', day='2025-03-26'),
                        note('b', '复核合同', knowledge={'todo': ['复核合同']}),
                        note('c', '合同', corrections=[dict(text='合同', kind='risk')])])
        with patch.object(capture, 'projection_evidence', evidence):
            expected = mem.projected(records, today='2025-03-31')
        self.assertEqual(mem.projected(records, today='2025-03-31'), expected)

import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from backend import memory_engine as mem
from scripts import pilot
from workstrand import analyze_as_of


def note(uid, body, **extra):
    return dict(taskMode='legacy', id=uid, title='', body=body, p='Pilot', day='2025-12-01',
                time=f'0{uid}:00', **extra)


class Reliability(unittest.TestCase):
    def test_history(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'desk.sqlite3'
            c = sqlite3.connect(path)
            self.addCleanup(c.close)
            c.execute('CREATE TABLE notes(id TEXT PRIMARY KEY,raw TEXT)')
            mem.setup(c, [])
            start = note('1', '明天提交报告')
            complete = note('2', '报告已提交')
            correction = note('2', '请核对，报告已提交', versions=[{}])
            rows = []
            for i, after in enumerate(([start], [start, complete], [start, correction], [start], [])):
                ts = f'2025-12-0{i+1}T01:00:00.000000+00:00'
                with patch.object(mem, 'now', return_value=ts):
                    mem.changes(c, rows, after)
                rows = after
                c.execute('DELETE FROM notes')
                c.executemany('INSERT INTO notes VALUES(?,?)', [(r['id'], json.dumps(r)) for r in rows])
            c.commit()

            def at(day):
                return analyze_as_of(path, 'Pilot', f'2025-12-0{day}T09:00:00+08:00')

            self.assertFalse(at(1)['tasks'][0]['done'])
            self.assertTrue(at(2)['tasks'][0]['done'])
            self.assertFalse(at(3)['tasks'][0]['done'])
            self.assertEqual(at(3)['events'][0]['source']['version'], 2)
            self.assertFalse(at(4)['events'])
            self.assertFalse(at(5)['tasks'])
            self.assertFalse(analyze_as_of(path, 'Other', '2025-12-02T01:00:00Z')['tasks'])
            for wrong in ('2025-12-01T00:59:59Z', '2025-12-02T12:00', '2999-01-01T00:00Z'):
                with self.assertRaises(ValueError):
                    analyze_as_of(path, 'Pilot', wrong)
            c.execute("UPDATE journal SET raw='{}' WHERE seq=3")
            c.commit()
            with self.assertRaisesRegex(ValueError, 'integrity'):
                at(2)
            c.close()

    def test_conflict_and_feedback(self):
        start = note('1', '明天提交报告')
        done = note('2', '报告已提交')
        cancel = dict(note('3', '报告已取消'), time='02:00')
        def read(*rows):
            return mem.projected([start, *rows], today='2025-12-01')
        conflict = read(cancel, done)
        self.assertFalse(conflict['1']['closed'])
        self.assertEqual(conflict['2']['eventStates']['报告已提交'], 'conflict')
        self.assertTrue(read(done, dict(cancel, ignoredEvents=['报告已取消']))['1']['closed'])
        self.assertFalse(read(dict(done, title='尚需确认'))['1']['closed'])
        self.assertFalse(read(dict(done, body='同事猜测，报告已提交'))['1']['closed'])

    def test_pilot(self):
        def report(raw):
            return pilot.aggregate(io.StringIO(','.join(pilot.FIELDS) + '\n' + raw), '2025-12-30')
        one = '2025-12-01,5,2,0,0,7,1,100,120\n'
        result = report(one + '2025-12-02,0,0,0,0,0,0,,\n')
        self.assertEqual(result['loggedDays'], 2)
        self.assertEqual(result['pairedDays'], 1)
        self.assertEqual(result['savedSeconds'], -20)
        self.assertEqual(result['falseReminders']['rate'], 0.4)
        self.assertIsNone(result['wrongClosures']['rate'])
        self.assertIsNone(report('')['savedSeconds'])
        for bad in [one + one, one.replace('5,2', '1,2'), one.replace('100', ''),
                    one.replace('100', 'private'), one.replace('12-01', '10-01')]:
            with self.assertRaises(ValueError):
                report(bad)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'sample.csv'
            pilot.main(['--template', path, '2025-12-30'])
            self.assertEqual(len(path.read_text().splitlines()), 31)
            with self.assertRaises(SystemExit):
                pilot.main(['--template', path, '2025-12-30'])


if __name__ == '__main__':
    unittest.main()

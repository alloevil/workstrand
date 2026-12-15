"""Deterministic property corpus and actual SQLite rollback on disposable files."""
from datetime import date,timedelta
import json
import os
from pathlib import Path
import random
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import server as s

NOTE=dict(id='a',day='2026-12-31',time='23:59',p='Pilot',title='First',body='原始内容')


class CalendarProperties(unittest.TestCase):
    def test_nested_days(self):
        seed=int(os.getenv('WS_SEED','1827'))
        rng=random.Random(seed)
        samples=[]
        for i in range(1200):
            valid=(date(1900,1,1)+timedelta(days=rng.randrange(100000))).isoformat()
            bad=rng.choice([valid[:8]+'32',valid[:5]+'00-01','1900-02-29',valid.replace('-',''),
                            '0000-01-01',None,0,valid+'T00:00:00Z'])
            value=valid if i%2 else bad
            field=rng.choice(['day','checks','ratings','reminders','support','against'])
            if field=='day':
                target=dict(day=value)
            elif field in ('support','against'):
                target=dict(decisions=[{field:dict(day=value)}])
            else:
                target={field:[{'until' if field=='reminders' else 'day':value}]}
            if rng.getrandbits(1):
                target=dict(versions=[dict(day=valid),target])
            row={**NOTE,**target}
            samples.append(row)
            try:
                s.validate_days(row)
                ok=True
            except ValueError:
                ok=False
            self.assertEqual(ok,bool(i%2),(seed,i,row))
        s.validate_days(dict(NOTE,reminders=[dict(until='dismissed')]))
        result=subprocess.check_output(['node','-e',"""
const tab=require('./tests/browser_context').openTab(new Map(),'zh')
const rows=JSON.parse(require('fs').readFileSync(0,'utf8'))
console.log(JSON.stringify(rows.map(x=>tab.dateIssues(x).length)))
"""],input=json.dumps(samples).encode())
        for i,count in enumerate(json.loads(result)):
            self.assertEqual(count,1-i%2,(seed,i,samples[i]))
        self.assertEqual(len(json.loads(result)),len(samples))
        print('Calendar seed',seed,len(samples),'paired checks')


class Integrity(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(s,'DATA',self.root))
        self.enterContext(patch.object(s,'AUTO',False))
        s.setup()
        s.update(dict(rows=[NOTE.copy()],rev=0))

    def snapshot(self):
        with s.db() as c:
            self.assertEqual(c.execute('PRAGMA integrity_check').fetchone()[0],'ok')
            state=s.state(c)
            return (state['rev'],state['rows'],list(c.execute('SELECT * FROM journal ORDER BY seq')),
                    list(c.execute('SELECT * FROM backups ORDER BY rev')))

    def test_journal_replay(self):
        from tests.journal_replay import replay, minimize

        def save(rev, rows):
            result = s.update(dict(rev=rev, rows=rows))
            return result['rev'] if result is not None else None

        def read():
            with s.db() as c:
                return s.state(c), s.dispatch('/journal', {})

        with tempfile.TemporaryDirectory() as tmp, patch.object(s, 'DATA', Path(tmp)):
            s.setup()
            seed = int(os.getenv('WS_SEED', '1827'))
            try:
                replay(seed, 100, save, read, s.setup)
            except AssertionError as failure:
                def reproduces(steps):
                    if steps[0][1][0] != 'put':
                        return False
                    with tempfile.TemporaryDirectory() as fresh, patch.object(s, 'DATA', Path(fresh)):
                        s.setup()
                        try:
                            replay(seed, 100, save, read, s.setup, steps=steps)
                        except AssertionError as other:
                            return (type(other), other.args) == (type(failure), failure.args)
                        return False
                reduced = minimize(failure.trace_prefix, reproduces)
                print('Reduced journal trace:', json.dumps(reduced), flush=True)
                raise

    def test_reducer(self):
        from tests.journal_replay import minimize
        trace = list(range(100))
        required = {5, 37, 92}
        self.assertEqual(minimize(trace, required.issubset), sorted(required))
        self.assertIsNone(minimize(trace, lambda steps: False))

    def test_disk_full(self):
        before=self.snapshot()
        connect=sqlite3.connect
        def bounded(*args,**kwargs):
            c=connect(*args,**kwargs)
            limit=c.execute('PRAGMA page_count').fetchone()[0]
            c.execute(f'PRAGMA max_page_count={limit}')
            return c
        with patch.object(sqlite3,'connect',bounded),self.assertRaises(sqlite3.OperationalError) as error:
            s.update(dict(rev=1,rows=[dict(NOTE,body='X'*524288)]))
        self.assertEqual(error.exception.sqlite_errorcode,sqlite3.SQLITE_FULL)
        self.assertEqual(self.snapshot(),before)
        self.assertEqual(s.update(dict(rev=1,rows=[dict(NOTE,title='retry')]))['rev'],2)
        self.assertIsNone(s.update(dict(rev=1,rows=[])))
        self.assertEqual(s.update(dict(rev=2),retry=True)['rev'],2)

    def test_restore_rollback(self):
        before=self.snapshot()
        for change in [dict(id='bad id'),dict(id='a'),dict(id='b',versions=[dict(day='2025-02-29')])]:
            with self.assertRaises((sqlite3.IntegrityError,ValueError)):
                s.update(dict(rev=1,rows=[dict(NOTE,title='new'),dict(NOTE,**change)]))
            self.assertEqual(self.snapshot(),before)
        updated=s.update(dict(rev=1,rows=[NOTE.copy()]))
        self.assertEqual(updated['rows'],[NOTE])

    def test_interrupted_migration(self):
        # Legacy database has records but no replay journal. Kill at first journal INSERT.
        with s.db() as c:
            c.execute('DROP TABLE journal')
        code="""
import server,sqlite3,os,sys
from pathlib import Path
server.DATA=Path(sys.argv[1])
server.AUTO=False
real=sqlite3.connect
def connect(*args,**kwargs):
    c=real(*args,**kwargs)
    def trace(sql):
        if 'INSERT INTO JOURNAL' in sql.upper(): os._exit(78)
    c.set_trace_callback(trace)
    return c
sqlite3.connect=connect
server.setup()
"""
        proc=subprocess.run([sys.executable,'-c',code,str(self.root)],timeout=30)
        self.assertEqual(proc.returncode,78)
        s.setup()
        recovered=self.snapshot()
        self.assertEqual(recovered[:2],(1,[NOTE]))
        self.assertEqual(len(recovered[2]),1)
        s.setup()
        self.assertEqual(self.snapshot(),recovered)


if __name__=='__main__':
    unittest.main()

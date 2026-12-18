"""All destructive operations are confined to a disposable extracted package."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import json, os, subprocess, sys, tempfile, zipfile
from pathlib import Path
from urllib.error import HTTPError
from tests.test_service import launch
from tests.coverage_map import entries, mapping, read

NOTE = dict(id='a', p='QA', title='Pilot', body='明天提交报告', day='2026-12-14', time='09:00')
# Interrupt the actual save transaction after the old rows have been removed.
CRASH = """
import os, sqlite3, server, sys
connect=sqlite3.connect
def inject(*a,**kw):
    conn=connect(*a,**kw)
    def stop(sql):
        if 'INSERT INTO NOTES' in sql.upper():
            os._exit(71)
    conn.set_trace_callback(stop)
    return conn
sqlite3.connect=inject
server.update(dict(rev=int(sys.argv[1]),rows=[%r]))
""" % NOTE


def race(call,rev):
    start=Barrier(4,timeout=15)
    def write(i):
        start.wait()
        row=dict(NOTE,title=f'writer-{rev}-{i}')
        try:
            updated=call('/save',dict(rev=rev,rows=[row]))
            assert updated['rev']==rev+1
            return row
        except HTTPError as e:
            assert e.code==409
    with ThreadPoolExecutor(max_workers=4) as pool:
        winners=[r for r in pool.map(write,range(4)) if r]
    assert len(winners)==1
    assert call('/state')['rows']==winners
    return winners


def verify(root):
    routes={}
    with launch(root) as send:
        def call(path,payload=None,expected=200):
            try:
                value=send(path,payload)
            except HTTPError as e:
                assert e.code==expected,(path,e.code)
                routes[path]=e.code
                return
            assert expected==200,path
            routes[path]=200
            return value
        assert b'Workstrand' in call('/')
        assert call('/state')['rev']==0
        rows=[NOTE,dict(NOTE,id='b',p='Other',title='Other-private-synthetic')]
        assert call('/save',dict(rev=0,rows=rows))['rev']==1
        call('/retry',dict(rev=1))
        for path in 'agent ask ontology owl reports editions retry-wiki calibrate acceptance probe preferences journal'.split():
            payload={'project':'QA','day':NOTE['day'],'q':'报告'} if path in ('agent','ask','ontology','owl','editions') else {}
            if path in ('ontology','owl'): payload.pop('q')
            if path=='owl': payload['facts']=[['triple','QA','includes','Pilot']]
            value=call('/'+path,payload)
            if path in ('agent','ontology'):
                assert 'Other-private-synthetic' not in json.dumps(value)
        data=call('/core',dict(tool='memory.search',args=dict(query='报告'),scope=dict(project='QA')))
        assert 'Other-private-synthetic' not in json.dumps(data)
        for path in 'facts synthesis deep-fusion wiki-revision project-links edition-review suggest'.split():
            call('/'+path,{},400)
        assert call('/state')['rows']==rows
        names=mapping(read('docs/COVERAGE.md'))
        codes={'标准请求':200,'拒绝无效请求':400}
        assert routes=={k:codes[names['api.'+k][0]] for k in entries()['api']},routes
        rev=call('/state')['rev']
        for _ in range(12):
            rows=race(send,rev)
            rev+=1
    crash=subprocess.run([sys.executable,'-X','utf8','-c',CRASH,str(rev)],cwd=root,timeout=30)
    assert crash.returncode==71, crash.returncode
    with launch(root) as send:
        state=send('/state')
        assert state['rev']==rev and state['rows']==rows
        assert send('/journal',{})['ok']
        assert send('/save',dict(rev=rev,rows=[NOTE]))['rev']==rev+1
    print('48 competing writes, crash rollback, restart and retry passed',routes)
    return routes


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        with zipfile.ZipFile('dist/Workstrand.zip') as z:
            z.extractall(tmp)
        from tests.journal_replay import accept, concurrent_accept
        with tempfile.TemporaryDirectory() as clean:
            with zipfile.ZipFile('dist/Workstrand.zip') as archive:
                archive.extractall(clean)
            accept(Path(clean), launch, int(os.getenv('WS_SEED', '1827')))
            concurrent_accept(Path(clean), launch)
        verify(Path(tmp))

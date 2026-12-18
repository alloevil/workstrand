"""Exercise two launches in a fresh, isolated, non-ASCII path."""
from contextlib import contextmanager
import json, os, subprocess, sys, tempfile, time, urllib.request, zipfile
from pathlib import Path
from urllib.error import HTTPError

# Bind an ephemeral loopback port and suppress opening a browser in CI.
bootstrap = """
import http.server, runpy, socketserver, webbrowser
class TestServer(http.server.ThreadingHTTPServer):
    def server_bind(self):
        # This numeric loopback fixture needs no reverse DNS lookup.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def __init__(self, address, handler):
        super().__init__(('127.0.0.1',0), handler)
        handler.do_GET.__globals__['HOST']='127.0.0.1:'+str(self.server_port)
        print('PORT',self.server_port,flush=True)
http.server.ThreadingHTTPServer=TestServer
webbrowser.open=lambda *_: False
runpy.run_path('portable.py',run_name='__main__')
"""

@contextmanager
def launch(root, prelude=''):
    env = {key: val for key,val in os.environ.items() if key.upper() in
           {'SYSTEMROOT','PATH','TEMP','TMP','WINDIR','LANG','LC_ALL','COMSPEC'}}
    interpreter = root/'runtime/python.exe'
    if os.name!='nt' or not interpreter.exists():
        interpreter=sys.executable
    proc=subprocess.Popen([interpreter,'-X','utf8','-B','-c',prelude + bootstrap],cwd=root,env=env,
                          stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,stdin=subprocess.DEVNULL)
    try:
        line=proc.stdout.readline().decode().strip()
        assert line.startswith('PORT '), 'Startup failed'
        base='http://127.0.0.1:'+str(int(line.split()[1]))
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        def call(path,payload=None):
            req=urllib.request.Request(base+path,None if payload is None else json.dumps(payload).encode(),
                                       {'Content-Type':'application/json','Origin':base})
            with opener.open(req,timeout=8) as response:
                body=response.read()
                return body if path=='/' else json.loads(body)
        yield call
    finally:
        if proc.poll() is None:
            proc.terminate()
        proc.wait(timeout=10)
        proc.stdout.close()

def exercise(package):
    with tempfile.TemporaryDirectory() as folder:
        root=Path(folder)/'服务验证 sample'
        with zipfile.ZipFile(package) as z:
            z.extractall(root)
        row=dict(id='sample',title='Initial help page',body='FAQ',day='2026-12-09',
                 time='10:00',p='Help',wiki=False)
        with launch(root) as call:
            assert b'Workstrand V16' in call('/')
            assert call('/state')['rev']==0
            call('/save',dict(rev=0,rows=[row]))
            # A bad entry late in a restore must leave both the revision and all records intact.
            for invalid in [dict(day=d) for d in ('0000-02-01','2026-02-30','2023-02-29','2026-04-31','20260101')]+[
                dict(checks=[dict(day='2026-02-30')]),dict(versions=[dict(day='2025-02-29')]),
                dict(ratings=[dict(day='2026-13-10')]),dict(reminders=[dict(until='2026-02-29')])]:
                try:
                    call('/save',dict(rev=1,rows=[dict(row,title='Replaced'),dict(row,id='bad',**invalid)]))
                except HTTPError as exc:
                    assert exc.code==400
                else:
                    raise AssertionError(invalid)
                persisted=call('/state')
                assert persisted['rev']==1 and persisted['rows']==[row]
            first=call('/journal',{})['first']
            time.sleep(0.02)
            call('/save',dict(rev=1,rows=[dict(row,title='Updated help page')]))
        with launch(root) as call:
            assert call('/state')['rows'][0]['title']=='Updated help page'
            history=call('/journal',dict(until=first))
            assert history['ok'] and history['rows']==[row]
            # Read the old version through the user-facing route with no model or live index.
            query=dict(q='Initial',project='Help',rev=2,validOn=row['day'],knownAt=first,
                       use=True,sag=True,sagContext=True,semantic=True,previous=['Updated help page'])
            view=call('/agent',query)
            assert view['historical'] and view['runtime']=='local' and view['sagText']==''
            assert [r['title'] for r in view['records']]==['Initial help page']
            assert 'Updated help page' not in json.dumps(view)
            assert not call('/agent',dict(query,ids=[]))['records']
            assert call('/state')['rev']==2
            leap=dict(row,day='2024-02-29',reminders=[dict(id='x',until='dismissed')])
            assert call('/save',dict(rev=2,rows=[leap]))['rows']==[leap]
        print(package,'restart and history OK')

if __name__=='__main__':
    for path in sys.argv[1:]:
        exercise(path)

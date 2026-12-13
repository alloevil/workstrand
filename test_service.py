"""Exercise two launches in a fresh, isolated, non-ASCII path."""
from contextlib import contextmanager
import json, os, subprocess, sys, tempfile, time, urllib.request, zipfile
from pathlib import Path

# Bind an ephemeral loopback port and suppress opening a browser in CI.
bootstrap = """
import http.server, runpy, webbrowser
class TestServer(http.server.ThreadingHTTPServer):
    def __init__(self, address, handler):
        super().__init__(('127.0.0.1',0), handler)
        handler.do_GET.__globals__['HOST']='127.0.0.1:'+str(self.server_port)
        print('PORT',self.server_port,flush=True)
http.server.ThreadingHTTPServer=TestServer
webbrowser.open=lambda *_: False
runpy.run_path('portable.py',run_name='__main__')
"""

@contextmanager
def launch(root):
    env = {key: val for key,val in os.environ.items() if key.upper() in
           {'SYSTEMROOT','PATH','TEMP','TMP','WINDIR','LANG','LC_ALL','COMSPEC'}}
    interpreter = root/'runtime/python.exe'
    if os.name!='nt' or not interpreter.exists():
        interpreter=sys.executable
    proc=subprocess.Popen([interpreter,'-X','utf8','-B','-c',bootstrap],cwd=root,env=env,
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
            assert b'Workstrand V15' in call('/')
            assert call('/state')['rev']==0
            call('/save',dict(rev=0,rows=[row]))
            first=call('/journal',{})['first']
            time.sleep(0.02)
            call('/save',dict(rev=1,rows=[dict(row,title='Updated help page')]))
        with launch(root) as call:
            assert call('/state')['rows'][0]['title']=='Updated help page'
            history=call('/journal',dict(until=first))
            assert history['ok'] and history['rows']==[row]
        print(package,'restart and history OK')

if __name__=='__main__':
    for path in sys.argv[1:]:
        exercise(path)

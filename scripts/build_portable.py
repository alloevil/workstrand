"""Build from an official embedded CPython distribution, with no third-party Python modules."""
import hashlib, io, sys, zipfile, urllib.request
from pathlib import Path
BASE=Path(__file__).resolve().parents[1]
url='https://www.python.org/ftp/python/3.14.10/python-3.14.10-embed-amd64.zip'
sha='90905e64a840557d8c1bc4f5b74db3d7ee85e3ffb217611cac1c7813acea4159'
files = [
    'LICENSE',
    'NOTICE',
    'THIRD_PARTY.txt',
    'VERSION',
    'acceptance.py',
    'check_jev.py',
    'ontology.schema.json',
    'portable.py',
    'server.py',
    'workstrand.py',
    # backend
    'backend/__init__.py',
    'backend/capture.json',
    'backend/capture.py',
    'backend/events.py',
    'backend/entry.py',
    'backend/grounding.py',
    'backend/langextract_adapter.py',
    'backend/deepfusion.py',
    'backend/fusion.py',
    'backend/claims.py',
    'backend/work_memory.py',
    'backend/terminology.py',
    'backend/alias_search.py',
    'backend/answer_types.py',
    'backend/qualifications.py',
    'backend/lexicon.py',
    'backend/work_terms.py',
    'backend/intelligence.py',
    'backend/memory_engine.py',
    'backend/facts.py',
    'backend/tools.py',
    'backend/owl_bridge.py',
    'backend/probe.py',
    'backend/runtime_agent.py',
    'backend/task_judgment.py',
    'backend/journal_mirror.py',
    'backend/journal_sync.py',
    # dist
    'dist/index.html',
    # docs
    'docs/PORTABLE.md',
    'docs/CORE_IMPLEMENTATION.zh-CN.md',
    'docs/Workstrand-Review.html',
    'docs/WORK_MEMORY_ACCEPTANCE.zh-CN.md',
    'docs/RELEASE.md',
    'docs/images/impact-zh.png',
    'docs/versions/V10.md',
    'docs/versions/V11.md',
    'docs/versions/V12.md',
    'docs/versions/V13.md',
    'docs/versions/V14.md',
    'docs/versions/V15.md',
    'docs/versions/V16.md',
    # examples
    'examples/impact.json',
    'examples/impact.zh.json',
    'examples/quality.json',
]

def build(data,output):
    if hashlib.sha256(data).hexdigest()!=sha:
        raise ValueError('Unexpected runtime checksum')
    with zipfile.ZipFile(io.BytesIO(data)) as embedded,zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED) as z:
        for name in embedded.namelist():
            body=embedded.read(name)
            if name=='python314._pth':
                body=b'python314.zip\r\n.\r\n..\r\n'
            z.writestr('runtime/'+name,body)
        for name in files:
            z.write(BASE/name,name)
        for cmd,flag in [('Start',''),('Model',' --model'),('SelfTest',' --test')]:
            bat='@echo off\r\nsetlocal\r\npushd "%~dp0" || exit /b 1\r\n"runtime\\python.exe" -X utf8 -B "portable.py"'+flag+'\r\nset "rc=%errorlevel%"\r\npopd\r\n'
            bat+=('pause' if cmd=='SelfTest' else 'if not "%rc%"=="0" pause')+'\r\nexit /b %rc%\r\n'
            z.writestr(cmd+'.bat',bat)
    with zipfile.ZipFile(output) as z:
        assert not z.testzip()
        assert set(['runtime/python.exe','runtime/python314.dll','runtime/LICENSE.txt','runtime/_sqlite3.pyd','runtime/sqlite3.dll','runtime/_ssl.pyd',*files])<=set(z.namelist())
        assert not any(n.startswith(('data/','config.json','notes/')) for n in z.namelist())
    print(output.name,hashlib.sha256(output.read_bytes()).hexdigest())
if __name__=='__main__':
    data=Path(sys.argv[1]).read_bytes() if len(sys.argv)>1 else urllib.request.urlopen(url,timeout=90).read()
    build(data,BASE/'dist/Workstrand-Win64.zip')

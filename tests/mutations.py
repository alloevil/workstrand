"""Mutate disposable source copies. Compilation or setup errors never count."""
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

TESTS={'schedule':['node','tests/schedules.js'],'events':['node','tests/test_events.js'],'attention':['node','tests/test_attention.js'],
       'storage':['node','tests/test_browser_writes.js'],'db':[sys.executable,'-m','tests.resilience']}
CASES=[
 ('schedule','bridge.js','const older=saved.unified?[]:', 'const older=false?[]:'),
 ('events','events.js','[x.p,!!x.demo,risk,object]','[!!x.demo,risk,object]'),
 ('events','events.js','[x.p,!!x.demo,risk,object]','[x.p,risk,object]'),
 ('events','events.js',"if(type==='reopened'||type==='returned')item.when=''","if(type==='returned')item.when=''"),
 ('attention','attention.js','downstream.when<task.when','downstream.when>task.when'),
 ('storage','bridge.js','&&localStorage.getItem(trashKey)===trashSnapshot',''),
 ('storage','bridge.js',"['checks','ratings','reminders']","['checks','ratings']"),
 ('storage','bridge.js','if(!unchanged())return false\n  if(generation','if(false)return false\n  if(generation'),
 ('storage','bridge.js','event.preventDefault()','void 0'),
 ('storage','bridge.js',"else window.removeEventListener('beforeunload',warnPendingWrite)",''),
 ('storage','bridge.js','if(migrating)localStorage.removeItem(trashKey)',''),
 ('storage','bridge.js','if(!unchanged())return false\n  if(generation','if(true)return false\n  if(generation'),
 ('db','server.py',"if d['rev']!=prev['rev']:",'if False:'),
]


def run():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        with zipfile.ZipFile('dist/Workstrand.zip') as z:
            z.extractall(root)
        def execute(cmd):
            return subprocess.run(cmd,cwd=root,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                                  encoding='utf8',errors='replace',timeout=120)
        def build():
            p=execute([sys.executable,'-m','scripts.package_app'])
            assert p.returncode==0,p.stdout[-600:]
        build()
        for cmd in TESTS.values():
            result=execute(cmd)
            assert result.returncode==0,result.stdout[-600:]
        for test,name,old,new in CASES:
            target=root/name if test=='db' else root/'src'/name
            src=target.read_text('utf8')
            assert src.count(old)==1,old
            try:
                target.write_text(src.replace(old,new),'utf8')
                if test in ('storage','db','schedule'):
                    build()
                result=execute(TESTS[test])
                assert result.returncode and 'AssertionError' in result.stdout and (
                    'resilience.py' if test=='db' else TESTS[test][1].split('/')[-1]) in result.stdout, (old,result.stdout[-550:])
                print('Detected',test,old[:45])
            finally:
                target.write_text(src,'utf8')


if __name__=='__main__':
    run()

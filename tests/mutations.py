"""Mutate disposable source copies. Compilation or setup errors never count."""
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

TESTS={'journal':[sys.executable,'-m','unittest','tests.test_upgrade.TestUpgrade.test_journal_concurrent_commit'],
       'ai':[sys.executable,'-m','tests.ai_eval'],
       'integrity':[sys.executable,'-m','tests.test_integrity'],
       'schedule':['node','tests/schedules.js'],'events':['node','tests/test_events.js'],'attention':['node','tests/test_attention.js'],
       'storage':['node','tests/test_browser_writes.js'],'db':[sys.executable,'-m','tests.resilience']}
CASES=[
 ('journal','backend/memory_engine.py',"c.execute('SAVEPOINT journal_view')","return _snapshot(c,until)"),
 ('db','backend/memory_engine.py','trash.pop(key,None)','pass'),
 ('ai','backend/intelligence.py','or not any(mem.visible_quote(t,q) for t in texts.get(k,[]))',''),
 ('ai','backend/intelligence.py',"obj['items'][:12]","obj['items'][:3]"),
 ('ai','backend/intelligence.py','for ref in refs:', 'for ref in refs[:1]:'),
 ('integrity','server.py',"('checks', 'ratings', 'reminders')","('checks', 'reminders')"),
 ('integrity','server.py',"('support', 'against')","('support',)"),
 ('integrity','server.py',"if index == 0 or 'day' in note:",'if index == 0:'),
 ('storage','bridge.js',"['support','against']","['support']"),
 ('storage','bridge.js',"key==='until'&&item.until==='dismissed'","key==='until'"),
 ('storage','bridge.js','const copy=JSON.parse(JSON.stringify(x))','const copy=x'),
 ('storage','bridge.js','values.length!==issues.length','false'),
 ('storage','bridge.js','const prior=new Map(baseline.map(x=>[x.id,x]))','const prior=new Map()'),
 ('storage','bridge.js','||copy.some(x=>dateIssues(x).length)',''),
 ('schedule','bridge.js','||reserved.has(id)',''),
 ('schedule','bridge.js','inlineTrash.filter(t=>t.note.id!==restored)','inlineTrash'),
 ('schedule','bridge.js','addToTrash(inlineTrash,removed)','inlineTrash'),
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
        survivors=[]
        for test,name,old,new in CASES:
            target=root/name if name.endswith('.py') else root/'src'/name
            src=target.read_text('utf8')
            assert src.count(old)==1,old
            try:
                target.write_text(src.replace(old,new),'utf8')
                if test in ('storage','db','schedule'):
                    build()
                result=execute(TESTS[test])
                file = 'test_upgrade.py' if test == 'journal' else (
                    TESTS[test][-1].split('.')[-1]+'.py' if name.endswith('.py') else TESTS[test][1].split('/')[-1])
                if not result.returncode:
                    survivors.append((test,name,old))
                    continue
                assert 'AssertionError' in result.stdout and file in result.stdout, (old,result.stdout[-550:])
                if test == 'journal':
                    assert 'self.assertTrue(view' in result.stdout, result.stdout[-550:]
                if old == 'trash.pop(key,None)':
                    assert 'AssertionError: journal contents diverged' in result.stdout, result.stdout[-550:]
                print('Detected',test,old[:45])
            finally:
                target.write_text(src,'utf8')
        killed=len(CASES)-len(survivors)
        print(f'Detected {killed}/{len(CASES)} targeted mutations ({killed/len(CASES):.1%})')
        assert not survivors,survivors


if __name__=='__main__':
    run()

"""Block insufficient coverage on changed executable lines and selected core branches."""
import ast
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from playwright.sync_api import sync_playwright,expect
from tests import calendar_browser

OUT=Path('dist/quality')
CORE={'server.py':('validate_days','update'),'src/interactions.js':('syncDay','writeDraft'),
      'src/bridge.js':('unchanged','writeBrowserRows')}


def changes(base):
    # Compare the actual checked out candidate, including PR merge results.
    names=subprocess.check_output(['git','diff','--diff-filter=ACMR','--name-only',base]).decode().splitlines()
    changed={}
    for name in names:
        if name=='src/ui.bundle.js' or not re.fullmatch(
                r'(?:src/.*\.(?:js|tsx?|html)|(?:backend/)?[^/]+\.py)',name):
            continue
        patch=subprocess.check_output(['git','diff','-U0',base,'--',name]).decode()
        changed[name]=set()
        for start,length in re.findall(r'^@@ .*?\+(\d+)(?:,(\d+))? @@',patch,re.M):
            changed[name].update(range(int(start),int(start)+int(length or 1)))
    return changed


def exercise(browser,app,collect):
    calendar_browser.run(browser,app,collect)
    p=browser.new_page(locale='zh-CN',timezone_id='Asia/Shanghai')
    errors=[]
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.clock.set_fixed_time('2026-12-14T02:00:00Z')
    p.goto(app.resolve().as_uri())
    expect(p.locator('#note')).to_be_visible()
    p.locator('#note').press('/')
    p.get_by_role('button',name='输入 /',exact=True).click()
    expect(p.locator('#note')).to_have_value('/')
    p.locator('#note').fill('')
    p.get_by_role('button',name='填入示例',exact=True).click()
    expect(p.locator('#note')).not_to_have_value('')
    p.locator('#note').press('Control+Enter')
    expect(p.locator('#note')).to_have_value('')
    assert p.evaluate("""async ()=>{
      const x=data[0]
      if(await writeBrowserRows([],null,'missing'))return false
      if(!await writeBrowserRows([],x))return false
      if(!await writeBrowserRows([x],null,x.id))return false
      if(!await writeBrowserRows([],x))return false
      const older={...x,body:'old backup'}
      if(!await writeBrowserRows([older,{...x,id:x.id+'-recovered-1'}]))return false
      const copy=browserTrash()[0].note
      if(copy.id!==x.id+'-recovered-2'||copy.body!==x.body)return false
      if(!await writeBrowserRows([x],null,copy.id))return false
      localStorage.setItem(trashKey,'[]')
      if(unchanged())return false
      localStorage.removeItem(trashKey)
      localStorage.setItem(workspaceKey,'[]')
      return !unchanged()
    }""")
    assert p.evaluate("""()=>{
      const entry={...data[0],p:'Oak',title:'Oak trees'}
      data=[entry]
      archive('Pine','','','','trees')
      if(filter!==''||term!=='trees'||filtered().length!==1)return false
      archive('Oak')
      if(filter!=='Oak'||filtered().length!==1)return false
      archive('__none__')
      return filter==='__none__'&&filtered().length===0
    }""")
    p.evaluate("switchWorkspace()")
    for n in (6,1,8,7,5,2,3,4,9,0):
        p.evaluate('n=>nav(n)',n)
        expect(p.locator('body')).to_have_attribute('data-page',str(n))
    assert not errors,errors
    collect(p)
    p.context.close()


def js_coverage(changed):
    files=[name for name in changed if name.startswith('src/')]
    subprocess.run(['node','tests/instrument/build.cjs',json.dumps(files)],check=True)
    data=json.loads((OUT/'initial.json').read_text())
    def collect(p):
        counts=p.evaluate("""()=>Object.fromEntries(Object.entries(window.__coverage__)
            .map(([k,v])=>[k,{s:v.s,b:v.b}]))""")
        for file,values in counts.items():
            for key,n in values['s'].items():
                data[file]['s'][key]+=n
            for key,nums in values['b'].items():
                for i,n in enumerate(nums):
                    data[file]['b'][key][i]+=n
    with sync_playwright() as pw:
        b=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'))
        exercise(b,OUT/'index.html',collect)
        b.close()
    (OUT/'javascript.json').write_text(json.dumps(data))
    return data


def measure(changed,js,py):
    results={}
    for name in sorted(set(CORE)|set(changed)):
        core=CORE.get(name,())
        if name.endswith('.py'):
            file=py.get(name,{})
            assert file,('No coverage',name)
            missed=set(file['missing_lines'])
            lines=set(file['executed_lines'])|missed
            spans={n.name:(n.lineno,n.end_lineno) for n in ast.parse(Path(name).read_text()).body
                   if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
            branches=[(line,hit) for hit,key in [(True,'executed_branches'),(False,'missing_branches')]
                      for line,_ in file[key]]
        else:
            file=js[name]
            lines={v['start']['line'] for v in file['statementMap'].values()}
            missed={v['start']['line'] for k,v in file['statementMap'].items() if not file['s'][k]}
            spans={f['name']:(f['loc']['start']['line'],f['loc']['end']['line']) for f in file['fnMap'].values()}
            branches=[(file['branchMap'][k]['loc']['start']['line'],bool(hit)) for k,v in file['b'].items() for hit in v]
        delta=lines & changed.get(name,set())
        if delta:
            results[name]=[len(delta-missed),len(delta),sorted(delta&missed)]
        for func in core:
            start,end=spans[func]
            checks=[(line,hit) for line,hit in branches if start<=line<=end]
            assert checks,(name,func)
            results[name+'#'+func]=[sum(hit for _,hit in checks),len(checks),[n for n,h in checks if not h]]
    print('Covered, total, missing',results)
    (OUT/'summary.json').write_text(json.dumps(results,indent=2))
    for key,(covered,total,_) in results.items():
        assert covered/total>=(.95 if '#' in key else .90),key


if __name__=='__main__':
    if not __debug__:
        sys.exit('Assertions disabled')
    base=sys.argv[1]
    if not base or not base.strip('0'):
        base='origin/main'
    delta=changes(base)
    measure(delta,js_coverage(delta),json.loads((OUT/'python.json').read_text())['files'])

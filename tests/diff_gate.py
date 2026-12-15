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


def draft_assistance(browser, app, collect):
    p=browser.new_page(locale='zh-CN')
    p.set_default_timeout(5000)
    host='http://127.0.0.1:8765/'
    errors=[]
    requests=[]
    p.on('pageerror',lambda e: errors.append(str(e)))
    settings=dict(name='',url='',auto=False,use=False,role='research',runtime='basic',locked=[])
    def service(route):
        r=route.request
        if r.url==host:
            return route.fulfill(content_type='text/html; charset=utf-8',body=app.read_bytes())
        if r.url==host+'state':
            return route.fulfill(json=dict(rows=[],rev=1,mode='sqlite',backend='QA',pending=0,failed=0))
        if r.url==host+'preferences':
            if r.post_data_json:
                settings.update(r.post_data_json['values'])
            return route.fulfill(json=settings)
        if r.url==host+'suggest':
            requests.append(r.post_data_json)
            if len(requests)==1:
                return route.fulfill(status=400)
            return route.fulfill(json=dict(project='审图',template='meeting',evidence='确定范围',fields={'1':'范围'}))
        route.abort()
    p.route('**/*',service)
    p.goto(host)
    note=p.locator('#note')
    note.fill('讨论项目，确定范围')
    p.locator('.entryAI button').click()
    panel=p.locator('.aiSettings')
    panel.locator('input[type=url]').fill('https://intranet.example/v1/chat/completions')
    panel.locator('input:not([type])').fill('fixture')
    panel.locator('select').last.select_option('meeting')
    panel.locator('input[type=checkbox]').last.check()
    panel.locator('button').click()
    expect(panel).to_be_hidden()
    expect(note).to_have_value('讨论项目，确定范围')
    assert settings['auto'] and settings['role']=='meeting' and not requests
    p.locator('.entryAI button').first.click()
    expect(p.locator('.entryAI')).to_contain_text('识别失败')
    note.fill('会议确定范围')
    expect(p.locator('.entryAI')).to_contain_text('议题 · 范围')
    assert len(requests)==2 and requests[-1]['automatic']
    expect(note).to_have_value('会议确定范围')
    p.get_by_role('button',name='同时采用').click()
    expect(p.get_by_role('combobox',name='项目',exact=True)).to_have_value('审图')
    assert note.input_value().startswith('会议确定范围\n会议纪要') and '议题：范围' in note.input_value()
    note.fill('讨论确定范围')
    expect(p.locator('.entryAI')).to_contain_text('追加模板')
    expect(p.locator('.entryAI')).not_to_contain_text('同时采用')
    assert requests[-1]['selected']=='审图'
    p.locator('.entryAI').get_by_text('忽略').click()
    expect(p.locator('.entryAI')).not_to_contain_text('追加模板')
    p.locator('.entryAI button').first.click()
    p.locator('.entryAI').get_by_text('追加模板',exact=False).click()
    assert '会议纪要' in note.input_value()
    p.locator('#side').get_by_text('AI 与 Agent 设置').click()
    expect(panel.locator('select').last).to_have_value('meeting')
    panel.locator('input[type=checkbox]').last.uncheck()
    panel.locator('button').click()
    expect(panel).to_be_hidden()
    p.evaluate('''()=>{
      const send=call
      window.finishDraft=null
      call=(path,payload)=>path==='suggest'?new Promise(ok=>window.finishDraft=ok):send(path,payload)
      render()
    }''')
    note.fill('稍后修改')
    p.locator('.entryAI button').first.click()
    p.wait_for_function('!!window.finishDraft')
    note.fill('修改后的内容')
    p.evaluate("window.finishDraft({project:'错误',template:'retro',evidence:'稍后'})")
    expect(note).to_have_value('修改后的内容')
    expect(p.locator('.entryAI')).not_to_contain_text('追加模板')
    assert not errors,errors
    collect(p)
    p.context.close()


def exercise(browser,app,collect):
    draft_assistance(browser,app,collect)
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
    collect(p)
    p.reload()
    # Use the same capture, save and checkboxes as the offline workspace.
    assert p.evaluate("""async ()=>{
      const a={id:'task',p:'Pine',title:'明天提交审图报告',body:'',day:'2026-12-10',time:'12:00'}
      const b={...a,id:'update',title:'审图报告已提交',day:'2026-12-11'}
      const view=(x,y)=>replayEvents([x,y],'2026-12-14')
      const initial=view(a,b).extract(a).items[0]
      if(initial.done||view({...a,taskMode:'legacy'},b).events.length)return false
      const change={workId:initial.workId,action:'completed',version:1,quote:b.title}
      const model=updates=>({...b,knowledge:{summary:'x',todo:[],people:[],risk:[],decision:[],insight:[],taskUpdates:updates}})
      for(const bad of [false,[{}],[change,change],[{...change,workId:'other'}],[{...change,version:2}],
        [{...change,quote:'伪造'}],[{...change,action:'accepted'}]]){
        if(view(a,model(bad)).extract(a).items[0].done)return false
      }
      const moved=model([{...change,action:'rescheduled',when:'2026-12-18'}])
      if(view(a,moved).extract(a).items[0].when!=='2026-12-18')return false
      const invalid=model([{...change,action:'rescheduled',when:'2026-02-30'}])
      if(view(a,invalid).events.length)return false
      const judged=model([change])
      for(const extra of [{parent:'missing'},{p:'Oak'},{ignoredEvents:[b.title]},{day:a.day}]){
        if(view(a,{...judged,...extra}).extract(a).items[0].done)return false
      }
      const result=view(a,judged)
      if(!result.extract(a).items[0].done||result.events[0].origin!=='model')return false
      const reopened={...judged,id:'again',day:'2026-12-12',title:'实际还没交',
        knowledge:{taskUpdates:[{...change,action:'reopened',quote:'实际还没交'}]}}
      if(replayEvents([reopened,a,judged],'2026-12-14').extract(a).items[0].done)return false
      if(!await save([a,judged])||!extract(get(a.id)).items[0].done)return false
      if(!await flip(a.id,0)||extract(get(a.id)).items[0].done)return false
      taskFlip(a.id,0)
      return true
    }""")
    p.wait_for_function("!busy && extract(get('task')).items[0].done")
    collect(p)
    p.reload()
    expect(p.locator('#note')).to_be_visible()
    assert p.evaluate("""()=>get('task').checks.map(c=>c.done)""")==[False,True]
    assert p.evaluate("""async ()=>{
      const a=get('task')
      if(revise({...a,taskMode:'legacy'},{...a,title:'编辑'}).taskMode!=='model')return false
      const flow={...a,id:'receipt',checks:[],closed:[],title:'示例科技承诺周五提供复核报告'}
      return await save([flow])
    }""")
    p.get_by_role('button',name='记录已催办',exact=True).first.click(timeout=4000)
    p.get_by_role('button',name='确认记录',exact=True).click(timeout=4000)
    p.wait_for_function("!busy && data.some(x=>x.taskAction?.action==='followed')")
    assert p.evaluate("()=>eventView.events.some(e=>e.origin==='user'&&e.status==='applied')")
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
    measure(delta,js_coverage(delta),{Path(k).as_posix():v for k,v in json.loads((OUT/'python.json').read_text())['files'].items()})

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
    saved=[]
    limits={}
    p.on('pageerror',lambda e: errors.append(str(e)))
    settings=dict(name='',url='',auto=False,use=False,role='research',runtime='hermes',locked=[])
    def service(route):
        r=route.request
        if r.url==host:
            return route.fulfill(content_type='text/html; charset=utf-8',body=app.read_bytes())
        if r.url==host+'state':
            return route.fulfill(json=dict(rows=[],rev=1,mode='sqlite',backend='QA',pending=0,failed=0))
        if r.url==host+'preferences':
            if r.post_data_json:
                assert 'runtime' not in r.post_data_json['values']
                settings.update(r.post_data_json['values'])
            return route.fulfill(json=settings)
        if r.url==host+'suggest':
            requests.append(r.post_data_json)
            if len(requests)==1:
                return route.fulfill(status=400)
            raw=requests[-1]['draft']
            if raw == '环境拿到了，等远岚发清单，我明天测试。':
                return route.fulfill(json=dict(withheld=1,steps=[dict(tool='search',count=1),dict(tool='search',count=2)],
                    items=[dict(raw=raw, project='审图', new=False, template='进展', evidence='环境拿到了',
                                fields=dict(activity='环境拿到了', waiting='等远岚发清单'),
                                facts=[dict(kind='todo',quote='我明天测试')], sources=[])]))
            if raw in ('青屿承诺周五提供图纸','青屿承诺周五提供清单'):
                return route.fulfill(json=dict(items=[dict(raw=raw,project='审图',new=False,
                    template='交付承诺',fields={},facts=[dict(kind='todo',quote=raw)],evidence=raw,sources=[],
                    event=dict(type='delivery',stage='promised',span=[0,len(raw)],fields=[],facts=[[0,len(raw)]]))]))
            parts=raw.splitlines(keepends=True)
            items=[dict(raw=v,project='审图' if not i else '云雀',new=bool(i),template='需求调研',
                        fields={'议题':'范围'},facts=[dict(kind='todo',quote='确定范围')],
                        event=dict(type='meeting',stage='held',span=[2,6],
                                   fields=[dict(name='议题',value='讨论范围',span=[4,6])],facts=[[2,6]]),
                        evidence='确定范围',sources=[dict(project='审图',day='2026-01-01',
                        excerpt='图纸',ref=1,corrected=True)]) for i,v in enumerate(parts)]
            return route.fulfill(json=dict(items=items))
        if r.url==host+'save':
            saved.append(r.post_data_json['rows'])
            if limits:
                limits['tooLongIds']=[x['id'] for x in saved[-1]
                                      if len(x['title']+'\n'+x['body'])>limits['extractLimit']]
            return route.fulfill(json=dict(rows=saved[-1],rev=1+len(saved),mode='sqlite',
                                          modelReady=True,suggestDraft=True,draftMemory=True,**limits))
        route.abort()
    p.route('**/*',service)
    p.goto(host)
    note=p.locator('#note')
    note.fill('讨论项目，确定范围')
    p.locator('.entryAI button').click()
    panel=p.locator('.aiSettings')
    panel.locator('input[type=url]').fill('https://intranet.example/v1/chat/completions')
    panel.locator('input:not([type])').fill('fixture')
    expect(panel.locator('select')).to_have_count(1)
    expect(panel).to_contain_text('Hermes Agent')
    panel.locator('select').select_option('meeting')
    panel.get_by_label('参考历史记录和我的纠正').check()
    panel.locator('input[type=checkbox]').last.check()
    panel.locator('button').click()
    expect(panel).to_be_hidden()
    expect(note).to_have_value('讨论项目，确定范围')
    assert settings['auto'] and settings['role']=='meeting' and not requests
    p.locator('.entryAI button').first.click()
    expect(p.locator('.entryAI')).to_contain_text('识别失败')
    note.fill('会议确定范围\n云雀确定范围')
    expect(p.locator('.entryAI section')).to_have_count(2)
    assert len(requests)==2 and requests[-1]['automatic'] and requests[-1]['memory']
    assert requests[-1]['version']==3 and requests[-1].get('agent') is True and requests[-1]['rev']==1
    expect(note).to_have_value('会议确定范围\n云雀确定范围')
    expect(p.get_by_label('归入项目').first).to_have_value('审图')
    expect(p.get_by_label('归入项目').last).to_have_value('')
    p.get_by_text('使用新项目',exact=False).click()
    p.locator('.entryAI .eventEvidence summary').first.click()
    expect(p.locator('.entryAI .eventEvidence mark').first).to_have_text('确定范围')
    expect(p.locator('.entryAI .eventEvidence').first).to_contain_text('讨论范围')
    expect(p.locator('.entryAI .eventEvidence').first).to_contain_text('事项分类待核对')
    p.get_by_label('模板名称').first.fill('技术对接')
    p.get_by_label('事项分类').first.select_option('decision')
    p.get_by_label('事项分类').last.select_option('')
    p.get_by_label('归入项目').last.select_option('云雀')
    p.locator('.entryAI').get_by_text('移除').last.click()
    note.press('Control+Enter')
    expect(note).to_have_value('')
    rows=saved[-1]
    assert len(rows)==2 and [r['p'] for r in rows]==['审图','云雀']
    a,b=[r['organised'] for r in rows]
    assert a['batch']==b['batch'] and a['raw']+b['raw']=='会议确定范围\n云雀确定范围'
    assert a['template']=='技术对接' and a['corrected'] and not b['fields']
    assert a['facts'][0]['kind']=='decision'
    assert rows[1].get('corrections')==[dict(text='确定范围',kind='')], 'Dismissal missing on save'
    assert not b['facts'] and not b['event']['facts']
    assert a['event']['facts']==[[2,6]] and b['event']['fields']==[]
    assert p.evaluate('validOrganisation(data[0])')
    assert p.evaluate("!validJournalEvent({...data[0].organised,event:{...data[0].organised.event,span:[2,500]}})")
    assert '图纸' not in json.dumps(rows,ensure_ascii=False)
    assert p.evaluate("capture(data[0]).items[0].k")== 'decision'
    assert p.evaluate("""()=>{
      const x=data[0]
      if(guess('项目：蓝杉')!=='蓝杉')return false
      try{normalize([{...x,organised:{...x.organised,raw:'overwritten'}}]);return false}catch{}
      try{composeEntries([{raw:'stale'}]);return false}catch{}
      const extra={...x,knowledge:{todo:['会议确定范围','确定范围']}}
      const values=capture(extra).items
      if(values.length!==1||values[0].k!=='decision')return false
      const reviewed={...x,decisions:[{quote:'确定范围'}]}
      return capture(reviewed).items[0].origin==='user'
    }""")
    p.locator('.entry').first.get_by_label('编辑记录').click()
    p.locator('#ep').select_option('!')
    p.locator('#editNewProject').fill('改正')
    p.locator('#modal #ok').click()
    expect(p.locator('#modal')).to_be_hidden()
    assert saved[-1][0]['p']=='改正' and saved[-1][0]['organised']['corrected']
    assert saved[-1][0]['organised']['raw']==a['raw'] and saved[-1][1]['id']==rows[1]['id']
    p.locator('.entry').first.get_by_label('编辑记录').click()
    p.locator('#eb').fill('核对后改为手动记录')
    p.locator('#modal #ok').click()
    expect(p.locator('#modal')).to_be_hidden()
    revised=saved[-1][0]['organised']
    assert revised['raw']=='会议确定范围\n核对后改为手动记录'
    assert revised['facts']==a['facts'] and revised['fields']==a['fields']
    assert 'event' not in revised
    assert saved[-1][0]['versions'][-1]['organised']['raw']==a['raw']
    note.fill('环境拿到了，等远岚发清单，我明天测试。')
    p.locator('.entryAI button').first.click()
    expect(p.locator('.entryAI')).to_contain_text('本次工作')
    expect(p.locator('.entryAI')).to_contain_text('等待对方')
    expect(p.locator('.entryAI select[aria-label="事项分类"]')).to_have_count(1)
    p.locator('.draftLookups summary').click()
    expect(p.locator('.draftLookups')).to_contain_text('补查 · 2')
    expect(p.locator('.entryAI')).to_contain_text('未通过复核')
    note.press('Control+Enter')
    expect(note).to_have_value('')
    expect(p.locator('.entry').first).to_contain_text('等待对方')
    expect(p.locator('.entry').first).to_contain_text('本次工作')
    assert p.evaluate("capture(data[0]).items.map(f=>f.v)")==['我明天测试']
    note.fill('青屿承诺周五提供清单')
    p.locator('.entryAI button').first.click()
    p.get_by_label('事项分类').first.select_option('')
    expect(p.locator('.entryAI .eventEvidence')).to_have_count(0)
    p.locator('.entryAI').get_by_text('忽略，仅保留原文').click()
    note.fill('青屿承诺周五提供图纸')
    p.locator('.entryAI button').first.click()
    p.get_by_text('不跟踪此事件',exact=True).click()
    expect(p.locator('.entryAI .eventEvidence')).to_have_count(0)
    expect(p.locator('.entryAI section')).to_have_count(1)
    p.locator('.entryAI').get_by_text('忽略，仅保留原文').click()
    note.fill('讨论确定范围')
    p.locator('.entryAI button').first.click()
    expect(p.locator('.entryAI section')).to_have_count(1)
    p.locator('.entryAI').get_by_text('忽略，仅保留原文').click()
    expect(p.locator('.entryAI section')).to_have_count(0)
    expect(note).to_have_value('讨论确定范围')
    assert p.evaluate("""()=>{
      const x={captureMode:'semantic',title:'可能明天提交报告',body:'',p:'',id:'rough'}
      if(capture(x).items.length||guess('改正')||guess('#A #B'))return false
      x.title='待办：提交报告'
      const row={...x,knowledge:{todo:['提交报告']}}
      const labels=capture(row).items
      if(labels.length!==1||labels[0].origin!=='user')return false
      return capture({...row,corrections:[{text:x.title,kind:'risk'}]}).items[0].k==='risk'
    }""")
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
    note.press('Control+Enter')
    expect(note).to_have_value('稍后修改')
    assert len(saved)==4
    note.fill('修改后的内容')
    p.evaluate("window.finishDraft({project:'错误',template:'retro',evidence:'稍后'})")
    expect(note).to_have_value('修改后的内容')
    expect(p.locator('.entryAI section')).to_have_count(0)
    p.evaluate("""()=>{
      const refs=[{id:data.find(x=>x.p==='改正').id,quote:'确定范围'}]
      const proof={frame:{op:'decision'},sources:[{...refs[0],project:'改正',day:today,field:'title',span:[2,6],digest:'1234567890abcdef'}]}
      const items=[{text:'决策已人工确认',refs,proof},{text:'解读',refs}]
      activeThread=[{items,role:'research',scope:JSON.stringify(['*','','']),q:'核对决定',steps:[],records:[],runtime:'test'}]
      window.sampleThread=activeThread
      goDesk(3)
    }""")
    p.locator('.claimStatus summary').click()
    expect(p.locator('.claimStatus')).to_contain_text('1234567890ab')
    expect(p.locator('.audit.proof').last).to_contain_text('模型解读')
    p.get_by_text('另存为 Wiki',exact=True).click()
    expect(p.locator('#modal')).to_be_visible()
    p.locator('#modal #ok').click()
    expect(p.locator('#modal')).to_be_hidden()
    assert saved[-1][0]['wiki'] and saved[-1][0]['derivedRefs'][0]['quote']=='确定范围'
    p.evaluate("""()=>{
      runtimeState.mode='sag-fast'
      runtimeState.semantic=true
      const send=call
      activeThread=window.sampleThread
      window.memoryCalls=[]
      call=(path,payload)=>{
        if(path==='journal'&&payload.view==='projects'){
          if(payload.validOn==='2025-04-02'){
            window.historyRejected=true
            return Promise.reject(new Error('Unavailable'))
          }
          return Promise.resolve({projects:['旧项目名']})
        }
        if(path!=='agent')return send(path,payload)
        memoryCalls.push(payload)
        const id=data.find(x=>x.p==='改正').id
        if(memoryCalls.length===1)return Promise.resolve({...activeThread[0],items:[],delivery:'candidates',revision:undefined,
          candidates:[{id,p:'改正',day:'2025-04-06',title:'缺少版本的候选',body:'缺少版本的候选正文',sourceVersion:1},
            {id:id+'-disputed',p:'改正',day:'2025-04-06',title:'待复核',body:'两位负责人',sourceVersion:1,issues:['conflict']},
            {id:id+'-history',p:'改正',day:'2025-04-06',title:'历史范围',body:'同名对象',sourceVersion:1,issues:['ambiguous']},
            {id:id+'-review',p:'改正',day:'2025-04-06',title:'缺少版本的可点候选',body:'缺少版本但带令牌',sourceVersion:1,candidateSelection:'R'.repeat(32)}],
          records:[{id,day:'2025-04-06',title:'缺少版本的候选',body:'缺少版本的候选正文',p:'改正'}]})
        if(memoryCalls.length===2)return Promise.resolve({...activeThread[0],items:[],delivery:'candidates',revision:payload.rev,
          candidates:[{id,p:'改正',day:'2025-04-06',title:'候选原文标题',body:'候选原文正文',sourceVersion:1,candidateSelection:'S'.repeat(32)}],
          records:[{id,day:'2025-04-06',title:'候选原文标题',body:'候选原文正文',p:'改正'}]})
        if(payload.ids&&memoryCalls.length===3)return Promise.resolve(null)
        if(payload.q==='版本冲突回归')return Promise.resolve(null)
        return Promise.resolve({...activeThread[0],historical:!!payload.validOn,sagCleanupUnconfirmed:payload.sagIndex,
          candidates:[],
          snapshotText:payload.validOn?{[id]:{title:'快照原文',body:'当时材料的最后一步'}}:undefined,
          records:[{id:data.find(x=>x.p==='改正').id,day:'2025-04-06',title:'快照原文',body:'当时材料',p:'改正'}]})
      }
      goDesk(3,{use:true})
    }""")
    query=p.locator('.workQuery')
    query.get_by_label('向量检索').check()
    query.get_by_label('SAG',exact=True).check()
    share=query.get_by_label('仅本次允许',exact=False)
    expect(query).to_contain_text('合计最多 1500 个字符')
    expect(query).to_contain_text('改写问题并向 SAG 补查一次')
    share.check()
    query.get_by_text('开始分析').click()
    expect(share).not_to_be_checked()
    assert p.evaluate('memoryCalls[0].sagContext && memoryCalls[0].semantic')
    assert p.evaluate('memoryCalls[0].sagIndex===false')
    expect(p.get_by_text('缺少版本的候选正文',exact=True)).to_be_visible()
    thread_before_missing_revision_click=p.evaluate('activeThread.length')
    calls_before_missing_revision_click=p.evaluate('memoryCalls.length')
    stale_candidate=p.locator('.candidateRecords article').filter(has_text='缺少版本的候选正文')
    for title,message in [('两位负责人','记录之间存在冲突，请核对时间线'),('同名对象','当前范围内无法确认此记录')]:
        readonly=p.locator('.candidateRecords article').filter(has_text=title)
        expect(readonly).to_contain_text(message)
        expect(readonly.get_by_role('button')).to_be_disabled()
    expect(stale_candidate).to_contain_text('候选来自旧页面，请刷新后重新检索')
    expect(stale_candidate.get_by_role(
        'button',name='用此记录限定问题范围',exact=True)).to_be_disabled()
    assert p.evaluate('memoryCalls.length')==calls_before_missing_revision_click
    assert not p.evaluate('memoryCalls.some(x=>Array.isArray(x.ids))')
    assert p.evaluate('activeThread.length')==thread_before_missing_revision_click
    assert not p.evaluate('activeThread.at(-1).items.length')
    p.locator('.candidateRecords article').filter(has_text='缺少版本但带令牌').get_by_role(
        'button',name='用此记录限定问题范围',exact=True).click()
    expect(p.get_by_role('alert')).to_contain_text('候选已过期，请刷新后重新检索')
    assert p.evaluate('memoryCalls.length')==calls_before_missing_revision_click
    query.get_by_text('开始分析').click()
    p.wait_for_function('memoryCalls.length===2')
    expect(p.get_by_text('候选原文正文',exact=True)).to_be_visible()
    p.evaluate('rev++')
    p.locator('.candidateRecords article').filter(has_text='候选原文正文').get_by_role(
        'button',name='用此记录限定问题范围',exact=True).click()
    p.wait_for_function('memoryCalls.length===3')
    expect(p.get_by_role('alert')).to_contain_text('候选已变化或过期，请重新检索')
    confirmed=p.evaluate('memoryCalls[2]')
    assert confirmed['q']==p.evaluate('memoryCalls[1].q') and confirmed['rev']==p.evaluate('memoryCalls[1].rev')
    assert confirmed['rev']!=p.evaluate('rev')
    assert confirmed['ids']==[p.evaluate("data.find(x=>x.p==='改正').id")]
    assert confirmed['project']=='改正'
    assert confirmed['sag'] is False and confirmed['sagContext'] is False and confirmed['semantic'] is False
    assert confirmed['candidateSelection']=='S'*32 and confirmed['previous']==[]
    assert 'sagText' not in confirmed
    p.locator('.candidateRecords article').filter(has_text='候选原文正文').get_by_role(
        'button',name='用此记录限定问题范围',exact=True).click()
    p.wait_for_function('memoryCalls.length===4')
    assert p.evaluate('memoryCalls[3].rev')==confirmed['rev']
    p.evaluate('rev--')
    p.locator('.audit.proof button.cite').first.click()
    expect(p.locator('#modal')).to_be_visible()
    p.keyboard.press('Escape')
    p.locator('details.audit').filter(has_text='快照原文').locator('summary').first.click()
    p.locator('details.audit button.cite').filter(has_text='快照原文').first.click()
    expect(p.locator('#modal')).to_be_visible()
    p.keyboard.press('Escape')
    query.locator('details summary').first.click()
    query.get_by_label('起始日').fill('2025-04-01')
    query.get_by_label('结束日').fill('2025-04-08')
    query.get_by_label('记录截至').fill('2025-04-02')
    p.wait_for_function("window.historyRejected===true")
    expect(query.get_by_label('项目范围').locator('option[value="改正"]')).to_have_count(0)
    query.get_by_label('记录截至').fill('2025-04-06')
    query.get_by_label('当时已知').fill('2025-04-07T09:30')
    picker=query.get_by_label('项目范围')
    expect(picker.locator('option[value="旧项目名"]')).to_have_count(1)
    expect(picker.locator('option[value="改正"]')).to_have_count(0)
    picker.select_option('旧项目名')
    expect(query.get_by_label('SAG',exact=True)).to_be_disabled()
    query.get_by_text('开始分析').click()
    expect(p.get_by_text('当时材料',exact=True)).to_be_visible()
    tail=p.get_by_text('当时材料的最后一步',exact=True)
    expect(tail).to_be_hidden()
    p.get_by_text('展开当时原文',exact=True).click()
    expect(tail).to_be_visible()
    expect(p.locator('#modal')).to_be_hidden()
    expect(p.get_by_text('另存为 Wiki',exact=True)).to_have_count(0)
    assert p.evaluate('memoryCalls.length')==5
    sent=p.evaluate('memoryCalls[4]')
    assert sent['project']=='旧项目名'
    assert sent['start']=='2025-04-01' and sent['end']=='2025-04-08'
    assert sent['validOn']=='2025-04-06' and sent['knownAt'].endswith('Z') and not sent['sagContext'] and not sent['semantic']
    expect(p.locator('.audit.proof .cite').first).to_be_disabled()
    query.get_by_text('回到现在').click()
    query.get_by_label('起始日').fill('')
    query.get_by_label('结束日').fill('')
    expect(tail).to_have_count(0)
    expect(picker.locator('option[value="旧项目名"]')).to_have_count(0)
    expect(query.get_by_label('SAG',exact=True)).to_be_enabled()
    # Journal search is separate from sharing excerpts with a model.
    for value, expected in [('off',''), ('ready','已同步'), ('pending','待同步'),
                            ('error','原文仍可用'), ('cleanup-error','未清除')]:
        label=p.evaluate("state=>{runtimeState.sagMirror=state;return journalMirrorStatus()}",value)
        assert (expected in label) if expected else not label
    p.evaluate("()=>{runtimeState.sagJournal=true;runtimeState.sagMirror='ready';runtimeState.mode='sag-deep';goDesk(3,{use:true})}")
    expect(query).to_contain_text('本机明文副本')
    expect(query).to_contain_text('所有项目当前可见的日志原文')
    expect(query).to_contain_text('桌面端共享的知识库')
    expect(query).to_contain_text('清理失败可能留下数据')
    expect(query).to_contain_text('深度模式')
    journal=query.get_by_label('SAG',exact=True)
    journal.check()
    expect(query).to_contain_text('重新建立临时索引')
    query.get_by_text('开始分析').click()
    expect(journal).not_to_be_checked()
    sent=p.evaluate('memoryCalls.at(-1)')
    assert sent['sag'] and sent['sagJournal'] and sent['sagIndex'] and sent['sagMode']=='sag-deep' and not sent['sagContext']
    expect(p.get_by_role('alert').filter(has_text='未能确认临时日志索引已移除')).to_be_visible()
    query.get_by_text('开始分析').click()
    p.wait_for_function('memoryCalls.length===7')
    assert not p.evaluate('memoryCalls.at(-1).sag')
    assert p.evaluate('memoryCalls.at(-1).sagIndex===false')
    # A revision conflict on the initial request must not append a broken turn.
    before_conflict = p.evaluate('activeThread.length')
    query.locator('#q').fill('版本冲突回归')
    journal.check()
    query.get_by_text('开始分析').click()
    expect(query.get_by_role('alert')).to_contain_text('请检查 SAG 知识库是否留有临时日志索引')
    expect(journal).not_to_be_checked()
    expect(query.locator('#q')).to_have_value('版本冲突回归')
    assert p.evaluate('memoryCalls.at(-1).sagIndex===true')
    assert p.evaluate('activeThread.length') == before_conflict
    query.get_by_text('开始分析').click()
    expect(query.get_by_role('alert')).to_contain_text('检查本地服务或刷新后重试')
    assert p.evaluate('memoryCalls.at(-1).sagIndex===false')
    assert p.evaluate('activeThread.length') == before_conflict
    p.evaluate("""()=>{
      const send=call
      window.wikiRefresh=[]
      const ui=window.WorkstrandUI
      window.WorkstrandUI={...ui,mount(node,api){
       window.reviewEdition=api.reviewGroup
       return ui.mount(node,api)
      }}
      call=(path,payload)=>{
       if(path==='edition-review'){
        window.sentReview=payload
        return Promise.resolve({status:'ready',pages:[{extraction:{partial:true},fusion:{status:'off'}}]})
       }
       if(path==='retry-wiki'){
        wikiRefresh.push(payload)
        return wikiRefresh.length===1?Promise.reject(new Error('stale revision')):Promise.resolve({ok:true})
       }
       if(path==='editions')return Promise.resolve({status:wikiRefresh.length===2?'ready':'stale',
        pages:[{...activeThread[0],id:1,current:wikiRefresh.length===2,at:today,
                extraction:{partial:wikiRefresh.length<2},fusion:{status:'off'}}]})
       return send(path,payload)
      }
      goDesk(8,{project:'改正'})
      window.WorkstrandUI=ui
    }""")
    # A successful action cannot turn a partially extracted edition into a final one.
    action=dict(project='改正',group='g1',head=0,action='accept')
    reviewed=p.evaluate('d=>reviewEdition(d)',action)
    assert p.evaluate('sentReview')==action and reviewed['status']=='partial'
    assert reviewed['pages'][0]['fusion']['partialExtraction'] is True
    expect(p.get_by_text('来源已经变化，请更新本项目的专题。')).to_be_visible()
    warning=p.get_by_text('本版为草稿，部分日志未完成提取或待办复核。',exact=False)
    expect(warning).to_be_visible()
    assert p.evaluate('wikiRefresh.length')==0
    p.get_by_role('button',name='仅更新本项目').click()
    expect(p.locator('#toast')).to_contain_text('未提交更新，请刷新后重试。')
    expect(p.get_by_text('来源已经变化，请更新本项目的专题。')).to_be_visible()
    p.get_by_role('button',name='仅更新本项目').click()
    expect(p.get_by_role('button',name='仅更新本项目')).to_have_count(0)
    assert p.evaluate('wikiRefresh') == [dict(project='改正',rev=p.evaluate('rev'))]*2
    expect(warning).to_have_count(0)
    expect(p.locator('.claimStatus summary')).to_contain_text('人工确认')
    p.get_by_text('另存为手写 Wiki',exact=True).click()
    expect(p.locator('#modal')).to_be_visible()
    p.keyboard.press('Escape')
    p.evaluate("""()=>{
      const page={...activeThread[0],day:today,kind:'review',current:false}
      openDialog('reports','历史报告',{reports:[page],claimLine,fusionLine})
    }""")
    p.locator('#modal details summary').first.click()
    expect(p.locator('#modal')).to_contain_text('历史快照')
    p.locator('#modal .aiText button').first.click()
    p.keyboard.press('Escape')
    # Check the new details alongside all existing navigation actions.
    p.evaluate("""()=>{
      const doc={id:'linked-wiki',title:'归档文档',body:'示例',wiki:true,p:'云雀',day:today,time:'08:00'}
      const original=data.find(x=>x.p==='改正'&&!x.wiki)
      data=[{...original,link:doc.id},data.find(x=>x.id!==original.id&&!x.wiki),doc]
      nav(0)
    }""")
    row=p.locator('.entry').first
    row.locator('details.suggestion > summary').click()
    expect(row.locator('details.suggestion')).to_contain_text('确定范围')
    for target in [row.locator('h3'),row.get_by_text('原文与依据'),row.get_by_text('补充后续'),row.get_by_text('归档文档')]:
        target.click()
        expect(p.locator('#modal')).to_be_visible()
        p.keyboard.press('Escape')
        expect(p.locator('#modal')).to_be_hidden()
    row.get_by_text('项目记忆').click()
    expect(p.locator('body')).to_have_attribute('data-page','4')

    # Save a long original alongside a different note whose task review was skipped.
    p.evaluate('nav(0)')
    task_id=p.evaluate("data.find(x=>x.p==='改正'&&!x.wiki).id")
    limits.update(auto=True,backend='QA',largeTasks=True,taskLimitIds=[task_id],extractLimit=14000)
    body='附录。'*4700+'末尾说明'
    note.fill('长文测试\n'+body)
    note.press('Control+Enter')
    notice='原文已保存。超长记录未自动提取，请拆分或缩短后再保存。'
    toast=p.locator('#toast')
    status=p.locator('#status')
    expect(toast).to_have_text(notice)
    expect(note).to_have_value('')
    assert saved[-1][0]['body']==body
    long_id=saved[-1][0]['id']
    expect(status).to_contain_text('1 条记录因长度跳过自动提取，当前字符上限 14000')
    expect(status).to_contain_text('允许发送超过 80 条待办摘录')
    expect(status).to_contain_text('1 条记录因候选超限跳过待办核对，请手动检查')
    assert p.evaluate('id=>skippedExtraction(id)',long_id)
    assert not p.evaluate('id=>skippedExtraction(id)',task_id)
    modal=p.locator('#modal')
    p.evaluate('id=>trace(id)',task_id)
    expect(modal).to_contain_text('此前待办候选超限，请手动核对')
    expect(modal).not_to_contain_text('此前因长度跳过自动提取')
    p.keyboard.press('Escape')
    p.evaluate("tip('')")
    p.locator('.entry').filter(has_text='长文测试').get_by_label('编辑记录').click()
    expect(modal.locator('h2')).to_contain_text('此前因长度跳过自动提取')
    expect(modal.locator('#eb')).to_have_value(body)
    modal.locator('#et').fill('长文修订')
    modal.locator('#ok').click()
    expect(modal).to_be_hidden()
    expect(toast).to_have_text(notice)
    assert saved[-1][0]['title']=='长文修订' and saved[-1][0]['body']==body
    p.evaluate('switchWorkspace()')
    expect(status).to_have_text('示例 · 仅本次有效')
    assert p.evaluate('ids=>ids.map(id=>extractionNotice(id))',[long_id,task_id])==['','']
    assert not p.evaluate('id=>skippedExtraction(id)',long_id)
    p.evaluate('switchWorkspace()')
    p.evaluate('id=>edit(id)',long_id)
    modal.locator('#eb').fill('缩短后的记录')
    modal.locator('#ok').click()
    expect(modal).to_be_hidden()
    expect(status).not_to_contain_text('因长度跳过')
    expect(status).to_contain_text('因候选超限')
    assert p.evaluate('id=>extractionNotice(id)',long_id)==''
    assert not errors,errors
    collect(p)
    p.context.close()


def core_fact_editor(browser, app, collect):
    """Exercise the actual local HTTP contract with synthetic data and instrumented JS."""
    import tempfile
    from unittest.mock import patch
    import server
    from tests.test_core import note
    with tempfile.TemporaryDirectory() as folder, patch.object(server,'DATA',Path(folder)), \
            patch.object(server,'AUTO',False), patch.object(server,'cfg',{}):
        server.setup()
        server.update(dict(rev=0,rows=[dict(note(),time='10:00',
                                            body=note()['body']+'\n阶段：试用 | 2026-04-08')]))
        from backend import runtime_agent
        def candidate(*args):
            return json.dumps(dict(changes=[dict(subject='星桥',predicate='owner',object='林工',
                                valid_from='2026-04-05',quote='4 月 5 日开始由林工负责星桥项目')]))
        p=browser.new_page(locale='zh-CN')
        p.set_default_timeout(4500)
        errors=[]
        p.on('pageerror', lambda e: errors.append(str(e)))
        host='http://127.0.0.1:8765/'
        def service(route):
            request=route.request
            if request.url==host:
                return route.fulfill(content_type='text/html; charset=utf-8',body=app.read_bytes())
            if request.url==host+'state':
                with server.db() as c:
                    return route.fulfill(json=dict(server.state(c),runtime='hermes',modelReady=True))
            if request.url in (host+'core',host+'facts',host+'journal'):
                try:
                    with patch.object(server,'opt',dict(AGENT_RUNTIME='hermes').get), \
                            patch.object(runtime_agent,'run_hermes',candidate):
                        data=server.dispatch(request.url[len(host)-1:],request.post_data_json)
                except ValueError:
                    return route.fulfill(status=400)
                return route.fulfill(json=data)
            return route.abort()
        p.route('**/*',service)
        p.goto(host)
        def click(label):
            p.get_by_role('button',name=label,exact=True).first.click()
        click('决策中心')
        click('时态查询')
        area=p.locator('[data-core="facts"]')
        def open_entry():
            area.get_by_text('登记、更正或撤回事实').click()
            area.get_by_label('选择原始日志').select_option('n')
        def commit():
            click('核对原文')
            expect(area.get_by_role('status')).to_contain_text('引文已定位')
            click('确认提交')
        open_entry()
        click('核对原文')
        expect(area.get_by_role('alert')).to_be_visible()
        click('用 Hermes 从本条日志提取事实建议')
        area.get_by_role('button',name='填入草稿',exact=False).click()
        expect(area.get_by_label('对象（原文用词）')).to_have_value('林工')
        area.get_by_label('关系').select_option('owner')
        area.get_by_label('对象（原文用词）').fill('林工')
        area.get_by_label('唯一原文片段').fill('4 月 5 日开始由林工负责星桥项目')
        area.get_by_label('生效日').fill('2026-04-05')
        # An obsolete preview must fail locally without changing the server revision.
        click('核对原文')
        expect(area.get_by_role('status')).to_contain_text('引文已定位')
        p.evaluate('()=>{rev++}')
        click('确认提交')
        expect(area.get_by_role('alert')).to_be_visible()
        p.evaluate('()=>{rev--}')
        commit()
        summary=area.get_by_text('星桥 · owner · 林工',exact=True).first
        expect(summary).to_be_visible()
        p.get_by_label('对比基准日（可选）').fill('2026-04-09')
        p.get_by_label('事实生效日').fill('2026-04-04')
        expect(area).to_contain_text('− 星桥 · owner · 林工')
        p.get_by_label('对比基准日（可选）').fill('')
        expect(area).to_contain_text('所选时间内没有已登记的事实')
        p.get_by_label('事实生效日').fill('2026-04-06')
        expect(summary).to_be_visible()
        open_entry()
        click('更正')
        area.get_by_role('button',name='取消',exact=True).click()
        click('更正')
        area.get_by_label('生效日').fill('2026-04-06')
        area.get_by_label('变更理由').fill('核对日期')
        commit()
        expect(area).to_contain_text('2026-04-06')
        open_entry()
        click('撤回')
        area.get_by_label('变更理由').fill('信息待核实')
        commit()
        expect(area).to_contain_text('所选时间内没有已登记的事实')
        project=p.locator('select[aria-label="项目"]').filter(has=p.locator('option',has_text='全部项目')).first
        project.select_option('星桥')
        expect(area).to_contain_text('所选时间内没有已登记的事实')
        delayed=[]
        p.route(host+'journal',lambda route:delayed.append(route),times=1)
        with p.expect_request(host+'journal'):
            p.get_by_label('事实生效日').fill('2026-04-09')
        p.get_by_label('事实生效日').fill('2026-04-10')
        expect(p.get_by_role('button',name='查询',exact=True).first).to_be_enabled()
        delayed[0].fulfill(json=dict(ok=False))
        p.route(host+'journal',lambda route:route.fulfill(json=dict(ok=False)),times=1)
        click('查询')
        expect(p.get_by_text('回放失败或变更链不一致，已停止推理。')).to_be_visible()
        click('查询')
        expect(area).to_contain_text('所选时间内没有已登记的事实')
        with server.db() as c:
            assert server.state(c)['rev']==4
        # R3-06: distinguish invalidation from an empty result, even without a visible predecessor.
        notice=dict(note='n',fact='x',predicate='owner',reason='dependency_unavailable')
        counter=dict(id='f',subject='星桥',predicate='owner',object='林工',status='Counterevidence',
                     evidence=dict(note='n',version=1,quote='林工不负责'),valid_from='2026-04-05')
        p.route(host+'journal',lambda route:route.fulfill(json=dict(
            ok=True,rows=[],facts=[counter],invalidations=[notice])),times=1)
        click('查询')
        expect(area).to_contain_text('必要依据不可用')
        expect(area).to_contain_text('反证')
        assert not errors,errors
        collect(p)
        p.context.close()


def prerequisite_evidence(browser, app, collect):
    p=browser.new_page(locale='zh-CN',timezone_id='Asia/Shanghai')
    p.set_default_timeout(5000)
    p.clock.set_fixed_time('2026-12-14T02:00:00Z')
    p.goto(app.resolve().as_uri())
    expect(p.locator('#note')).to_be_visible()
    assert p.evaluate("""async ()=>{
      const note=(id,title,body='')=>({id,title,body,time:'09:00',day:today,p:'材试',taskMode:'legacy',closed:[]})
      return await save([note('up','待办：明天标定'),note('down','待办：今天复检'),
        note('edge','送检安排','依赖：复检 | 标定')])
    }""")
    card=p.locator('.attentionItem').filter(has=p.get_by_text('待办：今天复检',exact=True))
    expect(card.locator('strong')).to_have_text('今天到期')
    details=card.locator('.priorityProof')
    expect(details.locator('summary')).to_contain_text('核对前置任务')
    details.locator('summary').click()
    quotes=details.locator('.prerequisite .priorityQuote')
    expect(quotes).to_have_count(2)
    for n,source in enumerate(('依赖：复检 | 标定','待办：明天标定')):
        expect(quotes.nth(n)).to_contain_text(source)
        quotes.nth(n).locator('.memoryEvidence').click()
        expect(p.locator('#modal .quote').first).to_contain_text(source)
        p.keyboard.press('Escape')
    # A completed prerequisite must disappear without closing the downstream work.
    upstream=p.locator('.attentionItem').filter(has=p.get_by_text('待办：明天标定',exact=True))
    upstream.get_by_role('button',name='完成',exact=True).click()
    expect(upstream).to_have_count(0)
    expect(card.locator('strong')).to_have_text('今天到期')
    expect(card.locator('.prerequisite')).to_have_count(0)
    p.evaluate("""()=>{
      const other=Array.from({length:4},(_,n)=>({...get('down'),id:'q'+n,title:'待办：样本'+n}))
      data=[get('down'),...other,{...get('edge'),body:other.map((_,n)=>'依赖：复检 | 样本'+n).join('\\n')}]
      render()
    }""")
    expect(details.locator('.prerequisite')).to_have_count(3)
    expect(details).to_contain_text('仅显示前三项')
    # Opening the first occurrence would highlight a cancellation in the title.
    assert p.evaluate("""async ()=>{
      const source={...get('q0'),title:'取消待办：明天标定',body:'待办：明天标定',captureMode:'semantic'}
      return await save([get('down'),source,{...get('edge'),body:'依赖：复检 | 标定'}])
    }""")
    expect(card.locator('strong')).to_have_text('今天到期')
    expect(card.locator('.prerequisite')).to_have_count(0)
    collect(p)
    p.context.close()


def exercise(browser,app,collect):
    prerequisite_evidence(browser,app,collect)
    core_fact_editor(browser,app,collect)
    draft_assistance(browser,app,collect)
    from tests.browser_qa import edit_saved_entries
    editor=browser.new_page(locale='zh-CN',timezone_id='Asia/Shanghai')
    editor.set_default_timeout(6000)
    editor.clock.set_fixed_time('2026-12-14T02:00:00Z')
    edit_saved_entries(editor,app,collect)
    # Follow the period and History links alongside the new action, including a legacy date.
    week=editor.locator('.switcher').get_by_text('周',exact=True)
    week.click()
    editor.locator('.readPeriod').first.click()
    expect(editor.locator('#modal .quote').first).to_be_visible()
    editor.keyboard.press('Escape')
    editor.locator('.agendaDate').first.click()
    expect(editor.locator('#note')).to_be_visible()
    week.click()
    editor.locator('.emptyDay').first.click()
    expect(editor.locator('#note')).to_be_visible()
    editor.evaluate("()=>{data[0].day='2026-02-30';archive()}")
    editor.locator('.hist .read').first.click()
    expect(editor.locator('#modal')).to_be_visible()
    editor.keyboard.press('Escape')
    editor.locator('.histday').filter(has_text='修正日期').click()
    expect(editor.locator('#ed')).to_have_value('')
    expect(editor.locator('#ok')).to_be_disabled()
    editor.keyboard.press('Escape')
    collect(editor)
    editor.context.close()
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
      // Capture the actual offline adapter passed to the UI. History must
      // use the archived version and drop decisions after the requested date.
      const original=window.WorkstrandUI, rows=data
      let adapter
      try{
        window.WorkstrandUI={...original,mount:(_,w)=>{adapter=w;return null}}
        const at='2026-12-01T00:00:00Z', later='2026-12-10T00:00:00Z'
        data=[{...x,createdAt:at,versions:[{title:'old',archivedAt:later,
           decisions:[{at},{at:later}],identityLog:[{at:later}]}]}]
        desk()
        const prior=(await adapter.snapshot('2026-12-05T00:00:00Z')).rows.find(r=>r.id===x.id)
        if(!prior||prior.title!=='old'||prior.decisions.length!==1||prior.identityLog.length)return false
      }finally{window.WorkstrandUI=original;data=rows}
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
      const delivery=(id,title,stage)=>({...a,id,title,captureMode:'semantic',day:'2026-12-0'+id,
        organised:{raw:title,evidence:title,facts:[],event:{type:'delivery',stage,span:[0,title.length]}}})
      const initialCommit=delivery('1','等待青屿提供图纸','requested')
      const revised=delivery('2','青屿承诺周五提供图纸','promised')
      const received=delivery('3','已收到青屿的图纸','received')
      const accepted=delivery('4','已验收通过青屿的图纸','accepted')
      if(capture({...received,title:'修改'}).updates.length||capture({...received,decisions:[{quote:received.title}]}).updates.length)return false
      const chain=(...rows)=>replayEvents([initialCommit,revised,...rows],'2026-12-14').extract(initialCommit).items[0]
      if(chain().state!=='rescheduled'||chain(received).state!=='received'||chain(accepted).done||
         !chain(received,accepted).done||chain({...received,p:'other'},accepted).done||
         chain(delivery('3','已收到青屿的图纸','accepted'),accepted).done)return false
      const rejected=delivery('5','已退回青屿的图纸','rejected')
      const contested=replayEvents([initialCommit,revised,received,accepted,rejected],'2026-12-14')
      if(!contested.extract(initialCommit).items[0].disputed||contested.events.at(-1).status!=='conflict')return false
      if(chain(received,accepted,{...rejected,p:'other'}).disputed)return false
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
    assert p.evaluate("""()=>{
      globalThis.workstrandDemoRows=day=>[{id:'scenario',day,time:'08:00',p:'演示',title:'拆分',body:'',demo:true}]
      const sample=sampleWorkspace()
      delete globalThis.workstrandDemoRows
      return sample.some(x=>x.id==='scenario')
    }""")
    for n in (6,1,8,7,5,2,3,4,9,0):
        p.evaluate('n=>nav(n)',n)
        expect(p.locator('body')).to_have_attribute('data-page',str(n))
    assert not errors,errors
    collect(p)
    p.context.close()


def review_docs(browser):
    # Static review must also work when opened from an extracted offline package.
    p = browser.new_page(viewport=dict(width=390, height=844))
    errors = []
    p.on('pageerror', lambda error: errors.append(str(error)))
    p.goto(Path('docs/Workstrand-Review.html').resolve().as_uri()+'#product/R4')
    p.locator('[data-act="sample:1"]').click()
    expect(p.locator('#sample')).to_contain_text('已决定暂停')
    p.locator('#note-R4').fill('核对补录时间')
    p.locator('[data-act="vote:3:2"]').click()
    p.reload()
    expect(p.locator('#note-R4')).to_have_value('核对补录时间')
    p.locator('[data-act="tab:1"]').click()
    expect(p.locator('.checks')).to_contain_text('test_two_clocks')
    assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
    p.locator('[data-act="sourceRow"]').click()
    expect(p.locator('tr.highlight')).to_contain_text('跨时间复盘')
    p.locator('[data-act="tab:2"]').click()
    p.locator('[data-act="filter:2"]').click()
    expect(p.locator('.panel.review')).to_have_count(1)
    p.locator('[data-act="tab:4"]').click()
    expect(p.locator('.moduleRow')).to_have_count(5)
    p.locator('.moduleRow[data-act="core:temporal"]').click()
    result = p.locator('#timeResult strong')
    expect(result).to_have_text(['两项均不可见', '林工负责，尚无试用事实'])
    p.locator('[data-act="preset:0"]').click()
    expect(result).to_have_text(['两项均不可见'] * 2)
    p.locator('[data-act="preset:2"]').click()
    expect(result).to_have_text(['林工负责，已进入试用'] * 2)
    p.locator('#note-temporal').fill('核对事实有效日')
    p.locator('#review-temporal [data-act$=":1"]').click()
    p.reload()
    expect(p.locator('#note-temporal')).to_have_value('核对事实有效日')
    expect(p.locator('.sideTitle')).to_contain_text('已认可 1 / 5')
    for key in ('ontology', 'evidence', 'wiki', 'retrieval'):
        p.locator(f'.coreNav [data-act="core:{key}"]').click()
        expect(p.locator('#note-' + key)).to_be_visible()
        expect(p.locator('.criteria li')).to_have_count(3)
        p.locator('[data-act="variant:1"]').click()
        expect(p.locator('[data-act="variant:1"]')).to_have_attribute('aria-pressed', 'true')
        assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
    p.locator('.coreNav [data-act="core:roadmap"]').click()
    expect(p.locator('.phase b')).to_have_text(['P' + str(i) for i in range(6)])
    p.locator('#phase-P1 a').click()
    p.locator('main [href="#product/R4"]').click()
    expect(p.locator('#note-R4')).to_have_value('核对补录时间')
    p.locator('[data-act="tab:5"]').click()
    expect(p.locator('.changePair')).to_contain_text('V2')
    expect(p.locator('.changeNav a')).to_have_count(8)
    p.locator('.changeNav a[href="#changes/D08"]').click()
    p.locator('[data-case="R7-04"] summary').click()
    expect(p.locator('[data-case="R7-04"]')).to_contain_text('通过条件')
    assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
    p.locator('main a[href="#docs/design-v1"]').click()
    expect(p.locator('[data-act="original:2"]')).to_have_attribute('aria-pressed', 'true')
    expect(p.locator('#full')).not_to_contain_text('技术决策记录')
    p.locator('[data-act="original:1"]').click()
    expect(p.locator('#full')).to_contain_text('技术决策记录')
    p.locator('[data-act="tab:6"]').click()
    expect(p.locator('details[data-check]')).to_have_count(31)
    for section, count in [('judge',13), ('X',12), ('L',14), ('Y',8), ('real',12), ('flow',11), ('diagnostic',20)]:
        p.locator(f'.changeNav a[href="#cases/{section}"]').click()
        p.locator('[data-act="unfold"]').click()
        expect(p.locator('details[data-check][open]')).to_have_count(count)
        assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
    assert not errors, errors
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
        review_docs(b)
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

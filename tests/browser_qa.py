"""Exercise only the packaged single file and the isolated sample page."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import tempfile
import zipfile
from tests import dialog_checks
from tests.coverage_map import validate_browser
from playwright.sync_api import expect, sync_playwright

PAGES=['工作台','每日简报','历史回顾','项目总览','决策中心','知识专题','Wiki 文档','Agent 助手','项目知识','产品进度']
QA=Path('dist/qa')
NOTE='#Pilot 启动会议\n待办：今天提交验收报告。\n决定：选择方案甲。'


def click(scope,label):
    scope.get_by_role('button',name=label,exact=True).first.click()


def enter(p,text):
    box=p.locator('#note')
    box.fill(text)
    box.press('Control+Enter')
    expect(box).to_have_value('')


def check(p,live,ids):
    click(p,'数据管理')
    with p.expect_download() as d:
        click(p,'备份 JSON')
    rows=json.loads(d.value.path().read_text(encoding='utf8'))
    click(p.locator('#modal'),'关闭')
    assert len(rows)==len(live)==len(set(x['id'] for x in rows))
    assert {x['title']:x['body'] for x in rows}==live
    for x in rows:
        assert ids.setdefault(x['title'],x['id'])==x['id']
    return [[x['title'],x['body'],x['id']] for x in rows]


def exercise(p,rng,n,log):
    live,trash,ids={},[],{}
    prefix=['add','add','edit','cancel','delete','restore','draft','reload','search']
    for i in range(n):
        options=['add','draft','reload']+(['restore'] if trash else [])
        if live:
            options+=['edit','delete','cancel','search']
        op=prefix[i] if i<len(prefix) else rng.choice(options)
        title=rng.choice(sorted(live)) if live else ''
        if op=='add':
            title=f'#QA item-{i:03d}'
        elif op=='restore':
            title=trash[-1][0]
        box=p.locator('#note')
        if op=='add':
            live[title]='合成内容 '+str(i)
            enter(p,title+'\n'+live[title])
        elif op in ('edit','delete','cancel'):
            click(p.locator('.entry').filter(has_text=title).first,'编辑记录')
            expect(p.locator('#et')).to_have_value(title)
            if op=='delete':
                click(p,'删除')
                trash.append((title,live.pop(title)))
                trash[:]=trash[-30:]
            else:
                changed=f'变更 {i} 中文 🧪'
                p.locator('#eb').fill(changed)
                if op=='edit':
                    click(p,'保存')
                    live[title]=changed
                else:
                    p.keyboard.press('Escape')
            expect(p.locator('#modal')).to_be_hidden()
        elif op=='restore':
            def bin_view():
                card=p.locator('.card').filter(has=p.get_by_role('heading',name=f'回收站 · {len(trash)}',exact=True))
                expect(card).to_be_visible()
                expect(card.get_by_role('button',name='恢复记录',exact=True)).to_have_count(len(trash))
                assert sorted(card.locator('.audit p').all_text_contents())==sorted(k for k,_ in trash)
                return card
            click(p,'决策中心')
            click(p,'回放与恢复')
            click(bin_view().locator('.audit').filter(has_text=title),'恢复记录')
            _,live[title]=trash.pop()
            expect(p.locator('.deskTabs .chosen')).to_have_text('决策记录')
            click(p,'回放与恢复')
            bin_view()
            click(p,'工作台')
        elif op=='search':
            p.keyboard.press('Control+k')
            p.locator('#term').fill(title)
            expect(p.locator('#modal')).to_contain_text(title)
            click(p.locator('#modal'),'关闭')
        else:
            if op=='draft':
                box.fill('未提交 '+str(i))
            p.reload()
            expect(box).to_be_visible()
            if op=='draft':
                expect(box).to_have_value('未提交 '+str(i))
                box.fill('')
        log.append([op,title,check(p,live,ids)])
    p.reload()
    expect(p.locator('#note')).to_be_visible()
    check(p,live,ids)


def hold(p):
    p.evaluate("""() => new Promise(ready => {
      navigator.locks.request('workstrand.sagdesk1', () => new Promise(release => {
        window.finishWrite = release
        ready()
      }))
    })""")


def release(p):
    p.evaluate('finishWrite()')
    p.wait_for_function('() => !busy')


def regressions(p,engine):
    box=p.locator('#note')
    enter(p,NOTE)
    hold(p)
    click(p,'完成')
    p.wait_for_function('() => busy')
    guard="() => !window.dispatchEvent(new Event('beforeunload',{cancelable:true}))"
    assert p.evaluate(guard)
    if engine=='chromium':
        with p.expect_event('dialog') as ev:
            p.evaluate('() => {setTimeout(()=>location.reload(),0)}')
        assert ev.value.type=='beforeunload'
    release(p)
    assert not p.evaluate(guard)
    p.reload()
    expect(box).to_be_visible()
    assert p.evaluate('data[0].closed.length')==1
    hold(p)
    box.fill('#Pilot 第一条')
    box.press('Control+Enter')
    box.fill('第二条草稿')
    release(p)
    p.reload()
    expect(box).to_have_value('第二条草稿')
    p.evaluate("changeDate('2026-12-13')")
    box.fill('前一天草稿')
    p.evaluate('changeDate(today)')
    hold(p)
    box.press('Control+Enter')
    p.evaluate("changeDate('2026-12-13')")
    release(p)
    expect(box).to_have_value('前一天草稿')
    p.evaluate('changeDate(today)')
    expect(box).to_have_value('')
    assert p.evaluate('data.length')==3
    # Independent tabs with the same starting revision must not overwrite.
    b=p.context.new_page()
    b.on('dialog',lambda d:d.accept())
    b.goto(p.url)
    expect(b.locator('#note')).to_be_visible()
    hold(p)
    for page,label in ((p,'并发甲'),(b,'并发乙')):
        page.locator('#note').fill(label)
        page.locator('#note').press('Control+Enter')
        page.wait_for_function('() => busy')
    release(p)
    b.wait_for_function('() => !busy')
    winner,loser=sorted((p,b),key=lambda page:len(page.locator('#note').input_value()))
    expect(winner.locator('#note')).to_have_value('')
    draft=loser.locator('#note').input_value()
    assert draft in ('并发甲','并发乙')
    loser.reload()
    expect(loser.locator('#note')).to_have_value(draft)
    loser.locator('#note').press('Control+Enter')
    expect(loser.locator('#note')).to_have_value('')
    assert sorted(loser.evaluate('data.slice(0,2).map(x=>x.title)'))==['并发乙','并发甲']
    if loser==b:
        p.reload()
        expect(box).to_be_visible()
    b.close()



def journeys(p):
    # Cross-feature checks use the restored workspace after the race tests.
    click(p,'决策中心')
    click(p,'核对')
    p.locator('#outcome').select_option('confirmed')
    p.locator('#reviewreason').fill('样本已验证')
    p.locator('#reviewreviewer').fill('测试员')
    click(p,'追加核对记录')
    expect(p.locator('#trace')).to_be_visible()
    click(p.locator('#modal'),'关闭')
    click(p,'工作台')
    entry=p.locator('.entry').filter(has_text='启动会议').first
    click(entry,'补充后续')
    p.locator('#more').fill('复核记录')
    click(p,'保存后续')
    expect(p.locator('#modal')).to_be_hidden()
    click(p,'工作台')
    child=p.locator('.entry').filter(has_text='复核记录').first
    click(child,'原文与依据')
    expect(p.locator('#modal')).to_contain_text('启动会议')
    click(p.locator('#modal'),'关闭')
    click(p,'Wiki 文档')
    p.locator('input[type=file][accept*=".md"]').first.set_input_files([
        dict(name='Guide.md',mimeType='text/markdown',buffer=b'# Guide'),
        dict(name='Readme.txt',mimeType='text/plain',buffer=b'Contents')])
    p.wait_for_function('data.filter(x=>x.wiki).length===2 && !busy')
    expect(p.locator('main')).to_contain_text('Guide')
    expect(p.locator('main')).to_contain_text('Readme')
    p.reload()
    expect(p.locator('#note')).to_be_visible()
    assert p.evaluate('data.filter(x=>x.wiki).length')==2


    click(p,'关联 Wiki')
    p.locator('#modal button').filter(has_text='Guide').first.click()
    enter(p,'Linked note')
    p.reload()
    expect(p.locator('#note')).to_be_visible()
    assert p.evaluate('''() => {
        const doc=data.find(x=>x.wiki&&x.title.includes('Guide'))
        return !!doc && data.find(x=>x.title==='Linked note')?.link===doc.id
    }''')


def migration(p):
    """Replay both commit boundaries, storage denial and a quota failure."""
    for committed in (False, True):
        p.evaluate("""async committed=>{
            const note={id:'old',day:'2026-12-14',title:'Recovered',p:'QA',body:'历史'}
            const trash=[{note,at:'2026-12-14T00:00:00Z'}]
            await transaction(s=>s.put(JSON.stringify(trash),trashKey))
            localStorage.setItem(trashKey,'migrating')
            localStorage.setItem(workspaceKey,JSON.stringify(committed?
              {format:1,unified:true,rows:[note],trash:[]}:[]))
        }""",committed)
        p.reload()
        expect(p.locator('#note')).to_be_visible()
        assert p.evaluate('[data.length,browserTrash().length]')==([1,0] if committed else [0,1])
        assert p.evaluate("localStorage.getItem(trashKey)!=='migrating'")
    p.evaluate("""()=>{
      const write=Storage.prototype.setItem
      Storage.prototype.setItem=function(k,v){
        if(k===workspaceKey)throw new DOMException('full','QuotaExceededError')
        return write.call(this,k,v)
      }
    }""")
    p.locator('#note').fill('保留草稿')
    p.locator('#note').press('Control+Enter')
    p.wait_for_function('() => !busy')
    p.reload()
    expect(p.locator('#note')).to_have_value('保留草稿')
    assert p.evaluate('data.map(x=>x.id)')==['old']
    p.add_init_script("""Object.defineProperty(window,'indexedDB',{
        get(){throw new DOMException('blocked','SecurityError')}
    })""")
    p.reload()
    expect(p.locator('#note')).to_have_value('保留草稿')
    enter(p,'#QA 长记录\n'+'甲乙丙'*2000)
    p.reload()
    expect(p.locator('#note')).to_be_visible()
    assert p.evaluate('data[0].body')=='甲乙丙'*2000
    assert p.evaluate("""async ()=>{
      const raw=backupText(data), password='synthetic-passphrase'
      const file=await protect(new TextEncoder().encode(raw),password)
      for(const [input,key] of [[file,'wrong-password'],[file.slice(0,-1),password]]){
        let refused=false
        try{await unlock(input,key)}catch{refused=true}
        if(!refused)return false
      }
      return new TextDecoder().decode(await unlock(file,password))===raw
    }""")


def compare_pixels(context, images):
    """Allow only small antialiasing differences, with both count and intensity bounds."""
    import base64
    canvas=context.new_page()
    try:
        diff=canvas.evaluate("""async images=>{
          const pixels=await Promise.all(images.map(async src=>{
            const img=new Image()
            img.src='data:image/png;base64,'+src
            await img.decode()
            const el=document.createElement('canvas')
            el.width=img.width
            el.height=img.height
            if(el.width!==1366||el.height!==900)throw Error('Unexpected viewport')
            const ctx=el.getContext('2d')
            ctx.drawImage(img,0,0)
            return ctx.getImageData(0,0,el.width,el.height).data
          }))
          const [a,b]=pixels
          let changed=0,peak=0
          for(let i=0;i<a.length;i+=4){
            const delta=Math.max(...[0,1,2,3].map(c=>Math.abs(a[i+c]-b[i+c])))
            if(delta)changed++
            peak=Math.max(peak,delta)
          }
          return {changed,peak}
        }""",[base64.b64encode(img).decode('ascii') for img in images])
        print('Dashboard pixel difference',diff)
        assert diff['changed']<=16 and diff['peak']<=32,diff
    finally:
        canvas.close()


def demo(p,url,rng,log,expected,pages):
    requests=[]
    navigation={url,url+'&theme=dark',url+'&theme=light',url+'&journal=1'}
    p.on('request',lambda r:requests.append(r.url)
         if not (r.is_navigation_request() and r.url in navigation) else None)
    response=p.goto(url)
    if url.startswith('https:'):
        assert response.ok and response.body()==expected
    snapshot='() => JSON.stringify([{...localStorage},{...sessionStorage}])'
    before=p.evaluate(snapshot)
    # Only the demo URL should remember appearance. Reloading must preserve it.
    theme=p.locator('html').get_attribute('data-theme')
    other='light' if theme=='dark' else 'dark'
    p.locator('.themeBtn').click()
    expect(p.locator('html')).to_have_attribute('data-theme',other)
    assert 'theme='+other in p.url and 'lang=zh' in p.url
    p.reload()
    expect(p.locator('html')).to_have_attribute('data-theme',other)
    assert not requests,requests
    p.locator('.themeBtn').click()
    expect(p.locator('html')).to_have_attribute('data-theme',theme)
    order=PAGES.copy()
    rng.shuffle(order)
    for i in range(30):
        if i%3==0:
            if p.locator('dialog.languagePanel[open]').count():
                click(p.locator('dialog.languagePanel[open]'),'取消')
            if p.locator('#modal[open]').count():
                click(p.locator('#modal'),'关闭')
            label=order[i//3]
            click(p.locator('#side'),label)
            expect(p.locator('#side button[aria-current=page]')).to_contain_text(label)
            log.append(['navigate',label])
        else:
            scope='dialog[open]' if p.locator('dialog[open]').count() else 'main'
            buttons=p.locator(scope+' button:visible:enabled')
            if not buttons.count():
                p.keyboard.press('Escape')
                log.append(['escape'])
                continue
            button=buttons.nth(rng.randrange(buttons.count()))
            log.append(['click',button.inner_text()[:60]])
            button.click()
        expect(p.locator('main')).not_to_be_empty()
    p.reload()
    expect(p.locator('#notice')).to_contain_text('公开演示')
    assert p.evaluate(snapshot)==before and not requests,requests
    for width in [1366,390]:
        p.set_viewport_size(dict(width=width,height=900))
        for label in PAGES:
            if width==390:
                click(p,'菜单')
            click(p.locator('#side'),label)
            expect(p.locator('#side button[aria-current=page]')).to_contain_text(label)
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth+1'),(width,label)
            expect(p.locator('main').get_by_role('button',name='',exact=True)).to_have_count(0)
            pages.append([width,p.locator('body').get_attribute('data-page'),label])
            p.screenshot(path=QA/f'{width}-{PAGES.index(label)}.png')
    # Compare repeat renders in the same environment, excluding hover and caret.
    if p.context.browser.browser_type.name=='chromium':
        p.set_viewport_size(dict(width=1366,height=900))
        click(p.locator('#side'),'工作台')
        expect(p.locator('#note')).to_be_visible()
        p.mouse.move(1,1)
        images=[]
        for n in (1,2):
            p.reload()
            expect(p.locator('#note')).to_be_visible()
            p.evaluate('document.fonts.ready.then(()=>true)')
            images.append(p.screenshot(path=QA/f'reload-{n}.png',animations='disabled',caret='hide'))
        compare_pixels(p.context, images)
    assert not requests and p.evaluate(snapshot)==before
    p.goto(url+'&journal=1')
    preview=p.locator('.entry details.suggestion')
    expect(preview).to_have_count(2)
    expect(preview.first).to_contain_text('需求调研')
    preview.first.locator('summary').click()
    expect(preview.first).to_contain_text('自动标注')
    expect(preview.last).to_contain_text('已纠正')
    assert not requests and p.evaluate(snapshot)==before


def edit_saved_labels(p,app,before_reload=None):
    """Two model suggestions share a line. Correct each quote independently."""
    url='http://127.0.0.1:8898/'
    p.route(url,lambda r:r.fulfill(content_type='text/html; charset=utf-8',body=app.read_bytes()))
    p.goto(url)
    expect(p.locator('#note')).to_be_visible()
    title='松塔今天排查管道漏水，明天检查阀门。'
    assert p.evaluate("""title=>{
        const raw=title+'\\n保留这条说明'
        const facts=['排查管道漏水','检查阀门'].map(quote=>({quote,kind:'todo'}))
        return save([{id:'span-note',p:'松塔',title,body:'保留这条说明',day:today,time:'09:00',
            wiki:false,captureMode:'semantic',organised:{raw,template:'巡检',fields:{},facts,
            evidence:'排查管道漏水',sources:[],batch:'sample',index:0,count:1}}])
    }""",title)
    original=p.evaluate("get('span-note').organised")

    def label(quote):
        return p.locator('#trace div.audit').filter(has=p.get_by_text(quote,exact=True)).locator('select')

    for previous,choice in [('todo',''),('','risk')]:
        click(p.locator('.entry'),'原文与依据')
        p.locator('#trace summary').filter(has_text='校正分类').click()
        target=label('排查管道漏水')
        expect(target).to_have_value(previous)
        expect(label('检查阀门')).to_have_value('todo')
        expect(label('保留这条说明')).to_have_value('')
        target.select_option(choice)
        click(p.locator('#trace'),'保存分类')
        expect(p.locator('#modal')).to_be_hidden()
        if before_reload:
            before_reload(p)
        p.reload()
        expect(p.locator('.entry h3')).to_have_text(title)
        assert p.evaluate("get('span-note').organised")==original
        actual=p.evaluate("extract(get('span-note')).items.map(o=>[o.v,o.k])")
        assert actual==([['排查管道漏水',choice]] if choice else [])+[['检查阀门','todo']]
    # Changing just the template must create a revision, even without text edits.
    def editor():
        p.locator('.entry .editEntry').click()
        expect(p.locator('#entryTemplate')).to_be_visible()

    def commit():
        p.locator('#modal #ok').click()
        expect(p.locator('#modal')).to_be_hidden()
        if before_reload:
            before_reload(p)
        p.reload()
        expect(p.locator('.entry')).to_be_visible()
        return p.evaluate("get('span-note')")

    editor()
    p.locator('#entryTemplate').fill('管道巡检')
    add=p.get_by_role('button',name='＋ 添加字段')
    add.click()
    p.get_by_label('字段名 1').fill('安排')
    p.get_by_label('原文片段 1').fill('不存在的证据')
    expect(p.locator('#ok')).to_be_disabled()
    p.get_by_label('原文片段 1').fill('明天检查阀门')
    add.click()
    p.get_by_label('字段名 2').fill('安排')
    p.get_by_label('原文片段 2').fill('漏水')
    expect(p.locator('#ok')).to_be_disabled()
    p.get_by_label('字段名 2').fill('问题')
    row=commit()
    assert row['versions'][-1]['organised']==original
    meta=row['organised']
    assert meta['template']=='管道巡检' and meta['corrected']
    assert meta['fields']=={'安排':'明天检查阀门','问题':'漏水'}
    editor()
    p.locator('#entryTemplate').fill('不应保存')
    p.keyboard.press('Escape')
    editor()
    expect(p.locator('#entryTemplate')).to_have_value('管道巡检')
    p.locator('.editTemplate button.link').nth(1).click()
    p.get_by_label('字段名 1').fill('计划')
    p.locator('#eb').fill('保留这条说明。补充说明。')
    row=commit()
    assert row['organised']['fields']=={'计划':'明天检查阀门'}
    assert row['organised']['raw']==title+'\n'+row['body']
    assert row['organised']['facts']==original['facts']
    assert row['versions'][-1]['organised']==meta
    assert p.evaluate("extract(get('span-note')).items.map(o=>o.k)")==['risk','todo']
    editor()
    p.locator('#eb').fill('保留这条说明。补充说明。\n明天记录温度。')
    p.locator('#modal #ok').click()
    expect(p.locator('#modal')).to_be_hidden()
    click(p.locator('.entry'),'原文与依据')
    p.locator('#trace summary').filter(has_text='校正分类').click()
    label('明天记录温度。').select_option('todo')
    click(p.locator('#trace'),'保存分类')
    expect(p.locator('#modal')).to_be_hidden()
    editor()
    p.locator('#eb').fill('保留这条说明。补充说明。\n取消明天记录温度。')
    expect(p.locator('#modal [role=status]')).to_contain_text('明天记录温度。')
    row=commit()
    assert row['organised']['fields']=={'计划':'明天检查阀门'}
    assert p.evaluate("extract(get('span-note')).items.map(o=>o.k)")==['risk','todo']
    editor()
    p.locator('#et').fill('松塔已取消明天检查阀门。')
    expect(p.locator('#modal [role=status]')).to_be_visible()
    row=commit()
    assert not row.get('organised') and not row.get('corrections')
    assert not p.evaluate("extract(get('span-note')).items")
    assert row['versions'][-1]['organised']['template']=='管道巡检'
    p.locator('.entry .editEntry').click()
    p.locator('.editTemplate summary').click()
    p.locator('#entryTemplate').fill('情况说明')
    row=commit()
    assert row['organised']['template']=='情况说明' and row['organised']['facts']==[]
    editor()
    p.locator('#entryTemplate').fill('')
    assert commit()['organised']['template']==''
    if before_reload:
        before_reload(p)


def edit_saved_entries(p,app,before_reload=None):
    """Exercise real storage in a separate origin, including history and period views."""
    edit_saved_labels(p,app,before_reload)
    url='http://127.0.0.1:8897/'
    p.route(url,lambda r:r.fulfill(content_type='text/html; charset=utf-8',body=app.read_bytes()))
    p.goto(url)
    expect(p.locator('#note')).to_be_visible()
    enter(p,'#Pilot 既有记录')
    original=p.evaluate('data[0].id')
    raw='  重新分配  \n\n  保留原文  \n'
    enter(p,raw)
    target=p.evaluate('data[0].id')
    def current():
        return p.evaluate('id=>get(id)',target)
    def open_editor(selector):
        row=p.locator(selector).filter(has_text='重新分配').first
        expect(row.locator('.editEntry')).to_have_text('编辑记录')
        click(row,'编辑记录')
        expect(p.get_by_label('所属项目')).to_be_visible()
    def save():
        p.locator('#modal #ok').click()
        expect(p.locator('#modal')).to_be_hidden()
    def cancel():
        p.keyboard.press('Escape')
        expect(p.locator('#modal')).to_be_hidden()
    project=p.locator('#ep')
    open_editor('.entry')
    expect(project).to_have_value('')
    project.select_option('Pilot')
    save()
    if before_reload:
        before_reload(p)
    p.reload()
    expect(p.locator('#note')).to_be_visible()
    row=current()
    assert row['p']=='Pilot' and row['sourceRaw']==raw and row['versions'][0]['p']==''
    assert p.evaluate("""id=>{
        try{normalize([{...get(id),sourceRaw:'unrelated'}])}catch{return true}
        return false
    }""",target)
    p.locator('.entry').filter(has_text='重新分配').first.locator('h3').click()
    assert p.locator('#modal .quote').first.text_content()==raw
    cancel()
    for period in ('周','月'):
        click(p.locator('.switcher'),period)
        open_editor('.agendaItem')
        project.select_option('')
        cancel()
        assert current()['p']=='Pilot' and len(current()['versions'])==1
    click(p.locator('#side'),'历史回顾')
    open_editor('.hist')
    project.select_option('')
    save()
    assert current()['p']==''
    open_editor('.hist')
    project.select_option('!')
    name=p.locator('#editNewProject')
    for invalid in ('   ','!','*','__none__'):
        name.fill(invalid)
        expect(p.locator('#ok')).to_be_disabled()
    name.fill('  新归属  ')
    save()
    assert current()['p']=='新归属'
    open_editor('.hist')
    p.locator('#et').fill('修订后的标题')
    p.locator('#eb').fill('修订后的正文')
    p.locator('#ed').fill('2026-01-12')
    save()
    row=current()
    assert (row['title'],row['body'],row['day'])==('修订后的标题','修订后的正文','2026-01-12')
    assert 'sourceRaw' not in row and row['versions'][-1]['sourceRaw']==raw
    assert [x['p'] for x in row['versions']]==['','Pilot','','新归属']
    assert p.evaluate("id=>data.length===2&&get(id).p==='Pilot'&&!get(id).versions?.length",original)
    p.locator('.histday').filter(has_text='2026-01-12').click()
    expect(p.locator('.entry h3')).to_have_text('修订后的标题')


def run(args):
    QA.mkdir(parents=True,exist_ok=True)
    (QA/"failure.png").unlink(missing_ok=True)
    report=dict(seed=args.seed,engine=args.engine,workspace=[],demo=[],errors=[],ok=False,
                pages=[],dialogs={},commit=os.getenv('GITHUB_SHA'),run=os.getenv('GITHUB_RUN_ID'))
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        options={}
        if args.engine=='chromium' and os.getenv('CHROMIUM_PATH'):
            options['executable_path']=os.environ['CHROMIUM_PATH']
        browser=getattr(pw,args.engine).launch(**options)
        ctx=browser.new_context(locale='zh-CN',timezone_id='Asia/Shanghai')
        ctx.set_default_timeout(10000)
        ctx.tracing.start(screenshots=True,snapshots=True)
        ctx.on('page',lambda page:page.on('pageerror',lambda e:report['errors'].append(str(e))))
        observed=set()
        def collect(msg):
            if msg.text.startswith('ws-dialog:'):
                observed.add(msg.text.split(':',1)[1])
        def checked(name,func,*params):
            observed.clear()
            func(*params)
            report['dialogs'][name]=sorted(observed)
        if not args.published:
            ctx.on('console',collect)
            ctx.add_init_script("""addEventListener('load',()=>{
              if(typeof openDialog!=='function')return
              const show=openDialog
              openDialog=function(kind,...args){
                const result=show.call(this,kind,...args)
                if(document.querySelector('#modal[open]')) console.info('ws-dialog:'+kind)
                return result
              }
            })""")
        def page():
            p=ctx.new_page()
            p.clock.set_fixed_time('2026-12-14T02:00:00Z')
            p.on('dialog',lambda d:d.dismiss() if d.type=='beforeunload' else d.accept())
            return p
        p=page()
        try:
            if not args.published:
                with zipfile.ZipFile('dist/Workstrand.zip') as z:
                    file=Path(z.extract('dist/index.html',tmp))
                assert file.read_bytes()==Path('dist/index.html').read_bytes()
                report['app']=hashlib.sha256(file.read_bytes()).hexdigest()
                ctx.route('http://127.0.0.1:8877/',lambda r:r.fulfill(content_type='text/html; charset=utf-8',body=file.read_bytes()))
                p.goto('http://127.0.0.1:8877/')
                expect(p.locator('#note')).to_be_visible()
                regressions(p,args.engine)
                checked('journeys',journeys,p)
                migration(p)
                p.close()
                p=page()
                edit_saved_entries(p,file)
                p.close()
                p=page()
                checked('capture',dialog_checks.capture,p,file,click,enter,NOTE)
                p.close()
                p=page()
                checked('reports',dialog_checks.reports,p,file,click)
                p.close()
                p=page()
                second=file.with_name('trial.html')
                second.write_bytes(file.read_bytes())
                p.goto(second.as_uri())
                expect(p.locator('#note')).to_be_visible()
                checked('exercise',exercise,p,random.Random(args.seed),args.steps,report['workspace'])
                p.close()
                p=page()
            file=Path(args.published or 'dist/demo/index.html')
            url='https://alloevil.github.io/workstrand/' if args.published else file.resolve().as_uri()
            report['sample']=hashlib.sha256(file.read_bytes()).hexdigest()
            demo(p,url+'?lang=zh',random.Random(args.seed),report['demo'],file.read_bytes(),report['pages'])
            assert not report['errors'], report['errors']
            validate_browser(report,args.engine,args.seed,args.steps,published=bool(args.published))
            report['ok']=True
        finally:
            (QA/'result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
            if not report['ok'] and not p.is_closed():
                p.screenshot(path=QA/'failure.png')
            ctx.tracing.stop(path=QA/'trace.zip')
            browser.close()


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--engine',default='chromium')
    parser.add_argument('--seed',type=int,default=8613)
    parser.add_argument('--steps',type=int,default=25)
    parser.add_argument('--published')
    run(parser.parse_args())

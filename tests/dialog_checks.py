"""Functional dialog journeys on isolated origins with synthetic inputs."""
import json
import re

from playwright.sync_api import expect


def download(p, button):
    with p.expect_download() as event:
        button.click()
    return event.value.path().read_text(encoding='utf8')


def capture(p, file, click, enter, note):
    url='http://127.0.0.1:8881/'
    p.route(url,lambda r:r.fulfill(content_type='text/html; charset=utf-8',body=file.read_bytes()))
    p.add_init_script("""Object.defineProperty(navigator,'clipboard',{
        value:{writeText:()=>Promise.reject(new Error('permission denied'))}})""")
    p.goto(url)
    m=p.locator('#modal')
    box=p.locator('#note')
    click(p,'创建项目')
    p.locator('#newName').fill('Pilot')
    p.locator('#newName').dispatch_event('keydown',dict(key='Enter',isComposing=True))
    expect(m).to_be_visible()
    p.locator('#newName').press('Enter')
    expect(p.locator('main')).to_contain_text('Pilot')
    expect(box).to_have_value('')
    box.press('/')
    click(m,'会议纪要')
    expect(box).to_have_value(re.compile('参与人：[\\s\\S]*待办：'))
    enter(p,note)
    click(p,'自动整理规则')
    expect(m).to_contain_text('#项目名')
    click(m,'关闭')
    click(p,'生成日报')
    click(p,'复制结果')
    fallback=m.locator('textarea[readonly]')
    expect(fallback).to_have_value(re.compile('提交验收报告'))
    click(m,'关闭')
    click(p,'知识专题')
    click(p,'AI 梳理')
    expect(m).to_contain_text('Model.bat')
    expect(m).to_contain_text('settings.sh')
    click(m,'关闭')
    click(p,'回看')
    expect(m).to_contain_text('提交验收报告')
    m.locator('input[type=date]').fill('2026-12-13')
    expect(m).to_contain_text('当时没有该专题的存档')
    click(m,'关闭')
    click(p,'准备会议')
    expect(m).to_contain_text('启动会议')
    brief=download(p,m.get_by_role('button',name='导出',exact=True))
    assert 'Pilot' in brief and '提交验收报告' in brief,brief
    if m.is_visible():
        click(m,'关闭')
    click(p,'工作台')
    backups(p,click)


def backups(p,click):
    m=p.locator('#modal')
    def snapshot():
        click(p,'数据管理')
        rows=json.loads(download(p,m.get_by_role('button',name='备份 JSON')))
        click(m,'关闭')
        return rows
    original=snapshot()
    assert len(original)==1 and original[0]['p']=='Pilot'
    click(p,'数据管理')
    click(m,'加密备份')
    secret='test-only-12345'
    m.locator('#pass1').fill(secret)
    m.locator('#vaultGo').click()
    expect(m.locator('#vaultError')).to_contain_text('不一致')
    m.locator('#pass2').fill(secret)
    with p.expect_download() as event:
        m.locator('#vaultGo').click()
    encrypted=event.value.path().read_bytes()
    assert encrypted and b'Pilot' not in encrypted
    expect(m).to_be_hidden()
    bad=dict(id='old',p='QA',title='Legacy',body='Check',day='2026-02-30',time='10:00')
    def repair():
        click(p,'数据管理')
        p.locator('#backup').set_input_files(dict(name='old.json',mimeType='application/json',
            buffer=json.dumps([bad]).encode()))
        expect(m).to_contain_text(bad['day'])
    repair()
    click(m,'关闭')
    assert snapshot()==original
    repair()
    m.locator('input[type=date]').fill('2026-02-28')
    click(m,'保存修正')
    expect(m).to_be_hidden()
    p.reload()
    corrected=snapshot()
    assert len(corrected)==1 and corrected[0]['id']=='old'
    assert corrected[0]['day']=='2026-02-28' and corrected[0]['versions'][0]['legacyDay']==bad['day']
    click(p,'数据管理')
    click(m,'恢复加密备份')
    m.locator('#vaultFile').set_input_files(dict(name='snapshot.wsbk',mimeType='application/octet-stream',buffer=encrypted))
    m.locator('#pass1').fill(secret+'x')
    m.locator('#vaultGo').click()
    expect(m.locator('#vaultError')).to_contain_text('未恢复数据')
    assert p.evaluate('data.map(x=>x.id)')==['old']
    m.locator('#pass1').fill(secret)
    m.locator('#vaultGo').click()
    expect(m).to_be_hidden()
    p.reload()
    assert snapshot()==original


def reports(p,file,click):
    """Intercept every request. No model or running workspace is contacted."""
    origin='http://127.0.0.1:8765'
    row=dict(id='a',p='Pilot',title='验收',body='待办：提交验收报告',day='2026-12-14',time='10:00')
    claim=dict(text='检查待办',refs=[dict(id='a',quote='提交验收报告')])
    draft=dict(items=[claim],omitted=0,batches=1)
    calls=[]
    def service(route):
        req=route.request
        if req.url==origin+'/':
            return route.fulfill(content_type='text/html; charset=utf-8',body=file.read_bytes())
        if req.url==origin+'/state':
            return route.fulfill(json=dict(rows=[row],rev=7,plus=True,modelReady=True,
                mode='sqlite',backend='QA',auto=False,pending=0,failed=0))
        if req.url==origin+'/reports':
            return route.fulfill(json=dict(reports=[dict(draft,day=row['day'],kind='review',current=False)]))
        if req.url==origin+'/synthesis':
            calls.append(req.post_data_json)
            return route.fulfill(json=draft if len(calls)>1 else dict(items=[]))
        route.abort()
    p.route('**/*',service)
    p.goto(origin+'/')
    m=p.locator('#modal')
    click(p,'每日简报')
    click(p,'自动报告')
    expect(m).to_contain_text('历史草稿')
    m.locator('summary').click()
    expect(m.locator('.aiText')).to_contain_text('提交验收报告')
    click(m,'关闭')
    click(p,'知识专题')
    click(p,'AI 梳理')
    expect(m).to_contain_text('Pilot')
    click(m,'生成草稿')
    expect(m).to_contain_text('没有可核对的引文')
    expect(m.get_by_role('button',name='导出 Markdown')).to_have_count(0)
    click(m,'生成草稿')
    md=download(p,m.get_by_role('button',name='导出 Markdown'))
    assert '检查待办' in md and '#a — 提交验收报告' in md
    assert len(calls)==2 and all(c['rev']==7 and c['mode']=='topic' and c['ids']==['a'] for c in calls)

"""Independent acceptance. Use only the ZIP, visible controls and downloaded files."""
import json
import os
import zipfile

from playwright.sync_api import expect, sync_playwright

PASSWORD='acceptance-only-2026'
NOTE='#验收 联合评审 🧪\n决定：保留样件。\n待办：周五安排复验。'


def click(p,name):
    p.get_by_role('button',name=name,exact=True).first.click()


def export(p,encrypted=False):
    click(p,'数据管理')
    if encrypted:
        click(p,'加密备份')
        p.get_by_placeholder('至少 12 个字符').fill(PASSWORD)
        p.get_by_placeholder('再次输入密码').fill(PASSWORD)
    with p.expect_download() as saved:
        click(p,'加密备份' if encrypted else '备份 JSON')
    content=saved.value.path().read_bytes()
    if encrypted:
        assert saved.value.suggested_filename.endswith('.wsbk') and '样件'.encode() not in content
        return content
    click(p.get_by_role('dialog'),'关闭')
    return json.loads(content)


def restore(p,blob,valid):
    click(p,'数据管理')
    click(p,'恢复加密备份')
    modal=p.get_by_role('dialog')
    modal.locator('input[type=file]').set_input_files(dict(name='backup.wsbk',
        mimeType='application/octet-stream',buffer=blob))
    modal.get_by_placeholder('至少 12 个字符').fill(PASSWORD)
    click(modal,'恢复加密备份')
    if valid:
        expect(modal).to_be_hidden()
    else:
        expect(modal.get_by_role('alert')).to_contain_text('未恢复数据')
        click(modal,'关闭')


def run(browser,html):
    errors=[]
    def fresh():
        p=browser.new_page(locale='zh-CN',timezone_id='Asia/Shanghai')
        p.set_default_timeout(8000)
        p.on('pageerror',lambda err:errors.append(str(err)))
        p.on('dialog',lambda d:d.accept())
        p.route('**/*',lambda r:r.fulfill(content_type='text/html; charset=utf-8',body=html)
                if r.request.url=='http://127.0.0.1:8889/' else r.abort())
        p.clock.set_fixed_time('2026-12-14T02:00:00Z')
        p.goto('http://127.0.0.1:8889/')
        return p
    origin=fresh()
    origin.get_by_role('textbox',name='工作记录',exact=True).fill(NOTE)
    click(origin,'保存记录')
    click(origin,'补充后续')
    origin.get_by_role('dialog').locator('textarea').fill('已安排复验')
    click(origin,'保存后续')
    expect(origin.get_by_role('dialog')).to_be_hidden()
    original=export(origin)
    assert len(original)==2
    parent=next(x for x in original if x['title']==NOTE.splitlines()[0])
    child=next(x for x in original if x['title']=='已安排复验')
    assert child['parent']==parent['id'] and parent['body']==NOTE.split('\n',1)[1]
    encrypted=export(origin,True)
    origin.context.close()

    target=fresh()
    target.get_by_role('textbox',name='工作记录',exact=True).fill('目标工作区')
    click(target,'保存记录')
    before=export(target)
    assert len(before)==1 and before[0]['title']=='目标工作区'
    for blob in (encrypted[:-1],encrypted[:-1]+bytes([encrypted[-1]^1])):
        restore(target,blob,False)
        target.reload()
        assert export(target)==before
    restore(target,encrypted,True)
    target.reload()
    assert export(target)==original
    target.keyboard.press('Control+k')
    target.get_by_role('searchbox').fill('已安排复验')
    expect(target.get_by_role('dialog')).to_contain_text('已安排复验')
    assert not errors,errors
    target.context.close()


if __name__=='__main__':
    with zipfile.ZipFile('dist/Workstrand.zip') as z:
        html=z.read('dist/index.html')
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'))
        run(browser,html)
        browser.close()
    print('Independent two-profile ZIP restoration passed')

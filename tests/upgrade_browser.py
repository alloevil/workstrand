"""Independent Chromium acceptance across historical builds. Use a full git checkout."""
from datetime import date, timedelta
import json
import os
from pathlib import Path
import subprocess
import tempfile
from time import monotonic
from unittest.mock import patch
import zipfile

from playwright.sync_api import expect, sync_playwright
from scripts import build_demo
from tests.browser_qa import compare_pixels

LEGACY='96b91da64bf93e4fca1dd06ff5ffcaf552b31598'
# The denser sidebar now exposes the settings button introduced in #27.
BASELINE='f5dc5f39a5e765d9e3a82b387cf736d12d8030e9'
THEME='a695f3c52c5fd24b680bd046bf96dc056ff5c5b4'
OUT=Path('dist/upgrade')


def old(commit):
    return subprocess.check_output(['git','show',commit+':dist/index.html'])


def visual_reference(commit):
    """Keep the historical UI and use the independently pinned theme for screenshots."""
    def styles(revision):
        return b''.join(subprocess.check_output(['git','show',revision+':src/'+name])
                        for name in ('design.css','progress.css'))
    page=old(commit)
    previous=styles(commit)
    assert page.count(previous)==1
    return page.replace(previous,styles(THEME))


def button(scope,label):
    return scope.get_by_role('button',name=label,exact=True).first


def backup(p):
    button(p,'数据管理').click()
    with p.expect_download() as event:
        button(p,'备份 JSON').click()
    rows=json.loads(event.value.path().read_text(encoding='utf8'))
    button(p.locator('#modal'),'关闭').click()
    return rows


def upgrade(p,app):
    version=old(LEGACY)
    url='http://127.0.0.1:8891/'
    p.route(url,lambda r:r.fulfill(content_type='text/html; charset=utf-8',body=version))
    p.goto(url)
    box=p.locator('#note')
    for title in ['Original','Recover']:
        box.fill('#Pilot '+title+'\n记录 🧪 '+title)
        box.press('Control+Enter')
        expect(box).to_have_value('')
    before=backup(p)
    assert len(before)==2 and len({x['id'] for x in before})==2
    button(p.locator('.entry').filter(has_text='Recover').first,'编辑记录').click()
    button(p,'删除').click()
    expect(p.locator('#modal')).to_be_hidden()
    assert [r['title'] for r in backup(p)]==['#Pilot Original']
    assert p.evaluate("JSON.parse(localStorage.getItem('workstrand.trash')).length") == 1
    version=app
    p.reload()
    expect(box).to_be_visible()
    button(p,'决策中心').click()
    button(p,'回放与恢复').click()
    button(p.locator('.audit').filter(has_text='Recover'),'恢复记录').click()
    expect(p.locator('.deskTabs .chosen')).to_have_text('决策记录')
    p.reload()
    assert p.evaluate("localStorage.getItem('workstrand.trash')") is None
    def content(rows):
        return sorted((r['id'],r['title'],r['p'],r['body'],r['day'],r['time']) for r in rows)
    assert content(before)==content(backup(p))
    button(p,'决策中心').click()
    button(p,'回放与恢复').click()
    expect(p.get_by_role('button',name='恢复记录',exact=True)).to_have_count(0)


def volume(p,app):
    url='http://127.0.0.1:8892/'
    p.route(url,lambda r:r.fulfill(content_type='text/html; charset=utf-8',body=app))
    p.goto(url)
    cdp=p.context.new_cdp_session(p)
    rows=[dict(id=str(i),day=str(date(2025,1,1)+timedelta(days=i%365)),time='12:00',
               title=f'验收-{i:05}',body=f'记录 {i}',p=f'Pilot{i%100}') for i in range(10000)]
    button(p,'数据管理').click()
    start=monotonic()
    p.locator('#backup').set_input_files(dict(name='load.json',mimeType='application/json',
        buffer=json.dumps(rows,ensure_ascii=False).encode()))
    expect(p.locator('#modal')).to_be_hidden(timeout=60000)
    metrics=dict(importSeconds=monotonic()-start,heapBytes=[],seconds=[])
    print('Import',metrics['importSeconds'],flush=True)
    for index in [0,4999,9999,42,8012,6944,9,7777,8,9182]:
        start=monotonic()
        p.reload()
        expect(p.locator('#note')).to_be_visible(timeout=60000)
        p.keyboard.press('Control+k')
        title=rows[index]['title']
        p.locator('#term').fill(title)
        expect(p.locator('#modal')).to_contain_text(title,timeout=15000)
        button(p.locator('#modal'),'关闭').click()
        result=backup(p)
        assert len(result)==len(rows)
        for row in result:
            expected=rows[int(row['id'])]
            assert all(row[k]==v for k,v in expected.items()),row['id']
        assert len({row['id'] for row in result})==len(rows)
        metrics['seconds'].append(monotonic()-start)
        cdp.send('HeapProfiler.collectGarbage')
        metrics['heapBytes'].append(cdp.send('Runtime.getHeapUsage')['usedSize'])
        (OUT/'load.json').write_text(json.dumps(metrics,indent=2))
        print(metrics,flush=True)
    assert max(metrics['seconds']+[metrics['importSeconds']])<90
    assert max(metrics['heapBytes'])<512*1024**2
    assert metrics['heapBytes'][-1]-metrics['heapBytes'][0]<64*1024**2


def expected_edit_actions(p):
    """Apply only the planned edit buttons to the reference page before comparison."""
    translations={"en":"Edit entry","zh":"编辑记录","de":"Eintrag bearbeiten","fr":"Modifier la note","es":"Editar entrada","ja":"記録を編集","ko":"기록 편집","zh-TW":"編輯記錄"}
    p.evaluate("""label=>{
        for(const b of document.querySelectorAll('article.entry > .row button[aria-label]')){
            if(!b.querySelector('svg'))continue
            b.className='link editEntry'
            b.textContent=label
            b.style.whiteSpace='nowrap'
        }
        for(const bar of document.querySelectorAll('.hist > .bar')){
            const spacer=document.createElement('div'),edit=document.createElement('button')
            spacer.className='grow'
            edit.className='link editEntry'
            edit.style.whiteSpace='nowrap'
            edit.textContent=label
            bar.append(spacer,edit)
        }
    }""",translations[p.evaluate('WSLocale.selected')])


def visual(p):
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        (root/'dist').mkdir()
        (root/'dist/index.html').write_bytes(visual_reference(BASELINE))
        with patch.object(build_demo,'ROOT',root):
            build_demo.build()
        for page in ('工作台','每日简报','项目总览','产品进度'):
            shots=[]
            for key,folder in [('base',root),('candidate',Path.cwd())]:
                p.goto((folder/'dist/demo/index.html').as_uri()+'?lang=zh')
                button(p.locator('#side'),page).click()
                expect(p.locator('#side button[aria-current=page]')).to_contain_text(page)
                if key=='base':
                    expected_edit_actions(p)
                p.mouse.move(1,1)
                p.evaluate('document.fonts.ready.then(()=>true)')
                shots.append(p.screenshot(path=OUT/f'{page}-{key}.png',animations='disabled',caret='hide'))
            compare_pixels(p.context,shots)


if __name__=='__main__':
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/"failure.png").unlink(missing_ok=True)
    with zipfile.ZipFile('dist/Workstrand.zip') as z:
        app=z.read('dist/index.html')
    assert app==Path('dist/index.html').read_bytes()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'))
        for case in (upgrade,volume,visual):
            print(case.__name__,flush=True)
            p=browser.new_context(locale='zh-CN',timezone_id='Asia/Shanghai',viewport=dict(width=1366,height=900)).new_page()
            errors=[]
            p.on('pageerror',lambda e:errors.append(str(e)))
            p.on('dialog',lambda d:d.accept())
            p.clock.set_fixed_time('2026-12-14T02:00:00Z')
            try:
                case(p) if case==visual else case(p,app)
                assert not errors,errors
            except Exception:
                p.screenshot(path=OUT/'failure.png',timeout=5000)
                raise
            finally:
                p.context.close()
        browser.close()

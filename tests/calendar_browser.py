"""Compare exported days against the user's local calendar, never app globals."""
from pathlib import Path
import json
import os
from playwright.sync_api import expect, sync_playwright


def check(browser,zone,start,expected,*,app,collect,draft=False,wake=False,template=False,backdate=False,future=False,interrupt=False,example=False):
    context=browser.new_context(locale='zh-CN',timezone_id=zone)
    try:
        p=context.new_page()
        p.set_default_timeout(5000)
        p.clock.install(time=start-60)
        p.clock.pause_at(start)
        p.goto(app.resolve().as_uri())
        box=p.locator('#note')
        expect(box).to_be_visible()
        if future:
            p.evaluate("changeDate('2027-01-01')")
            box.fill('已有草稿')
            p.evaluate("changeDate('2026-12-31')")
        if backdate:
            p.evaluate("changeDate('2024-01-17')")
        if draft:
            box.fill('跨日草稿')
        p.clock.run_for(10000)
        if wake:
            p.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
        if template:
            box.press('/')
            p.get_by_role('button',name='会议纪要',exact=True).click()
        elif example:
            p.get_by_role('button',name='填入示例',exact=True).click()
        elif not draft:
            box.fill('新记录')
        if interrupt:
            p.get_by_role('button',name='数据管理',exact=True).click()
        if backdate:
            box.blur()
        p.clock.run_for(20)
        if interrupt:
            p.locator('#modal').get_by_role('button',name='关闭',exact=True).click()
        if future:
            expect(box).to_have_value('已有草稿\n新记录')
        box.press('Control+Enter')
        expect(box).to_have_value('')
        p.get_by_role('button',name='数据管理',exact=True).click()
        with p.expect_download() as event:
            p.get_by_role('button',name='备份 JSON',exact=True).click()
        rows=json.loads(event.value.path().read_text(encoding='utf8'))
        assert len(rows)==1 and rows[0]['day']==expected,(zone,expected,rows)
        if future:
            assert rows[0]['title']=='已有草稿' and rows[0]['body']=='新记录'
        if zone=='America/New_York' and expected.startswith('2026'):
            assert rows[0]['time']==('03:00' if expected.endswith('03-08') else '01:00')
        if draft:
            assert rows[0]['title']=='跨日草稿'
        if collect:
            collect(p)
        print(zone,expected,'passed')
    finally:
        context.close()


def travel(browser,app):
    # Cross the date line in an existing tab and wake it after a suspended interval.
    ctx=browser.new_context(locale='zh-CN')
    try:
        p=ctx.new_page()
        cdp=ctx.new_cdp_session(p)
        cdp.send('Emulation.setTimezoneOverride',dict(timezoneId='Asia/Shanghai'))
        p.clock.set_fixed_time('2026-12-15T02:00:00Z')
        p.goto(app.resolve().as_uri())
        box=p.locator('#note')
        expect(box).to_be_visible()
        cdp.send('Emulation.setTimezoneOverride',dict(timezoneId='America/Los_Angeles'))
        p.evaluate("window.dispatchEvent(new Event('pageshow'))")
        box.fill('时区切换')
        box.press('Control+Enter')
        expect(box).to_have_value('')
        p.get_by_role('button',name='数据管理',exact=True).click()
        with p.expect_download() as event:
            p.get_by_role('button',name='备份 JSON',exact=True).click()
        row,=json.loads(event.value.path().read_text(encoding='utf8'))
        assert (row['day'],row['time'])==('2026-12-14','18:00'),row
        print('Live timezone switch passed')
    finally:
        ctx.close()


def planned_tasks(browser,app,collect):
    ctx=browser.new_context(locale='zh-CN',timezone_id='Asia/Shanghai')
    try:
        p=ctx.new_page()
        p.clock.set_fixed_time('2026-12-31T02:00:00Z')
        p.goto(app.resolve().as_uri())
        forward=p.get_by_role('button',name='下一时段',exact=True)
        back=p.get_by_role('button',name='上一时段',exact=True)
        tasks=p.locator('.deskRail .quickTask')
        box=p.locator('#note')
        forward.click()
        box.fill('#Tango 活动准备。\n待办：订咖啡')
        box.press('Control+Enter')
        expect(box).to_have_value('')
        expect(p.locator('.entry')).to_have_count(1)
        expect(tasks).to_have_count(1)
        expect(tasks).to_contain_text('订咖啡')
        back.click()
        expect(tasks).to_have_count(0)
        forward.click()
        tasks.get_by_role('checkbox').click()
        expect(tasks).to_have_count(0)
        if collect:
            collect(p)
    finally:
        ctx.close()


def run(browser,app=Path('dist/index.html'),collect=None):
    planned_tasks(browser,app,collect)
    if browser.browser_type.name=='chromium':
        travel(browser,app)
    from functools import partial
    scenario=partial(check,browser,app=app,collect=collect)
    from datetime import datetime
    def stamp(iso):
        return int(datetime.fromisoformat(iso).timestamp())
    start=stamp('2026-12-31T23:59:55+08:00')
    scenario('Asia/Shanghai',start,'2027-01-01')
    scenario('Asia/Shanghai',start,'2026-12-31',draft=True)
    scenario('Asia/Shanghai',start,'2024-01-17',backdate=True)
    scenario('Asia/Shanghai',start,'2027-01-01',template=True)
    scenario('Asia/Shanghai',start,'2027-01-01',future=True)
    scenario('Asia/Shanghai',start,'2027-01-01',interrupt=True)
    scenario('Asia/Shanghai',start,'2027-01-01',example=True)
    scenario('America/New_York',stamp('2024-02-28T23:59:55-05:00'),'2024-02-29',wake=True)
    scenario('Pacific/Auckland',stamp('2024-02-29T23:59:55+13:00'),'2024-03-01')
    scenario('America/New_York',stamp('2026-03-08T01:59:55-05:00'),'2026-03-08')
    scenario('America/New_York',stamp('2026-11-01T01:59:55-04:00'),'2026-11-01')


if __name__=='__main__':
    import sys
    engine=sys.argv[1] if len(sys.argv)>1 else 'chromium'
    with sync_playwright() as pw:
        b=getattr(pw,engine).launch(executable_path=os.getenv('CHROMIUM_PATH') if engine=='chromium' else None)
        run(b)
        b.close()

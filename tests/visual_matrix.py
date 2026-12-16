"""Compare page and modal layouts to the reviewed #17 build in the same engine."""
import json
import os
from pathlib import Path
import re
import sys
from playwright.sync_api import expect, sync_playwright
from tests.coverage_map import entries, read
from tests.upgrade_browser import expected_edit_actions, visual_reference
from tests.browser_qa import compare_pixels

BASE='47b0181d85d7abdf84878ac308f0f63b4cb53bea'
OUT=Path('dist/visual')
# Render states are separate from the real click-and-export journeys.
DIALOGS={
    'brief':'prepare(x.id)',
    'copy':"openDialog('copy',word('复制结果','Copy'),{text:x.title})",
    'data':'manage()',
    'dates':"repairDates({...x,day:'2025-02-29'},()=>{})",
    'follow':'follow(x.id)',
    'help':'help()',
    'link':'linkDoc()',
    'past':"openDialog('past',word('回看专题','Review topic'),{today,hint:x.p,read:async()=>[x]})",
    'project':'createProject()',
    'reports':"openDialog('reports',word('自动报告','Automatic reports'),{reports:[]})",
    'review':"decisionForm(x.id,extract(x).items.findIndex(o=>o.k==='decision'))",
    'search':'findOverlay()',
    'setup':'modelDraft(true)',
    'source':'trace(x.id)',
    'synthesis':"openDialog('synthesis',word('AI 专题梳理','AI topic synthesis'),{rows:[x],scope:x.p})",
    'template':"$('note').dispatchEvent(new KeyboardEvent('keydown',{key:'/',bubbles:true}))",
    'vault':'secureDialog(false)',
}


def check_contrast(p):
    # Sample the rendered text, including inherited and color-mixed tag colors.
    samples=p.evaluate("""()=>{
        const ctx=document.createElement('canvas').getContext('2d')
        function channels(color){
            ctx.fillStyle=color
            ctx.fillRect(0,0,1,1)
            return Array.from(ctx.getImageData(0,0,1,1).data).slice(0,3)
        }
        return ['body','#side .active','#note','#note::placeholder','.compose .primary',
                '.week .primary','.week .primary small','.entry .tag'].map(selector=>{
            const [target,pseudo]=selector.split('::')
            const el=document.querySelector(target)
            const fg=getComputedStyle(el,pseudo?'::'+pseudo:null).color
            let container=el
            while(getComputedStyle(container).backgroundColor==='rgba(0, 0, 0, 0)'){
                container=container.parentElement
            }
            return [selector,channels(fg),channels(getComputedStyle(container).backgroundColor)]
        })
    }""")
    def luminance(rgb):
        channels=(c/255 for c in rgb)
        return sum(w*(v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4)
                   for v,w in zip(channels,(.2126,.7152,.0722)))
    for selector,fg,bg in samples:
        low,high=sorted(map(luminance,(fg,bg)))
        assert (high+.05)/(low+.05)>=4.5,(selector,fg,bg)


def load(browser,lang,theme,content,errors):
    p=browser.new_page(locale='zh-CN',timezone_id='Asia/Shanghai',color_scheme=theme,
                       viewport=dict(width=1366,height=900))
    p.set_default_timeout(8000)
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.clock.set_fixed_time('2026-12-14T02:00:00Z')
    p.add_init_script(f"localStorage.setItem('workstrand.language',{json.dumps(lang)})")
    p.route('**/*',lambda r:r.fulfill(content_type='text/html; charset=utf-8',body=content)
            if r.request.url=='http://127.0.0.1:8895/' else r.abort())
    p.goto('http://127.0.0.1:8895/')
    expect(p.locator('#note')).to_be_visible()
    assert p.evaluate('[WSLocale.selected,document.documentElement.dataset.theme]')==[lang,theme]
    p.evaluate("""()=>{
        data=sampleWorkspace().map(x=>({...x,demo:false}))
        nav(0)
        const original=openDialog
        openDialog=function(type,...args){
          window.shown=type
          return original(type,...args)
        }
    }""")
    check_contrast(p)
    return p


def snapshot(p,kind,key,reference=False):
    if kind=='page':
        p.evaluate('n=>nav(n)',int(key))
        expect(p.locator('body')).to_have_attribute('data-page',key)
        expect(p.locator('main')).not_to_be_empty()
    else:
        if key=='past':
            # Past loads rows asynchronously. Avoid taking a first layout at
            # the shorter empty state, then recentering when rows arrive.
            p.evaluate("modal.style.display='none'")
        p.evaluate("()=>{window.shown=null;const x=get('trial-a');"+DIALOGS[key]+"}")
        expect(p.locator('#modal[open] h2')).not_to_be_empty()
        assert p.evaluate('window.shown')==key
        if key=='past':
            expect(p.locator('#modal .audit')).to_have_count(1)
            p.evaluate("""()=>{
                modal.style.removeProperty('display')
                modal.querySelector('button').focus()
            }""")
            expect(p.locator('#modal .audit')).to_be_visible()
    if reference:
        expected_edit_actions(p)
    p.evaluate("document.fonts.ready.then(()=>true)")
    p.mouse.move(1,1)
    shot=p.screenshot(animations='disabled',caret='hide')
    if kind=='dialog':
        p.evaluate("modal.close()")
        expect(p.locator('#modal')).to_be_hidden()
    return shot


def compare(browser,lang,theme,baseline,candidate):
    errors=[]
    pages=[load(browser,lang,theme,content,errors) for content in (baseline,candidate)]
    cases=[]
    try:
        for kind in ('page','dialog'):
            if kind=='dialog':
                for p in pages:
                    p.evaluate('nav(0)')
            for key in entries()[kind]:
                label=f'{lang}-{theme}-{kind}-{key}'
                shots=[snapshot(p,kind,key,reference=i==0) for i,p in enumerate(pages)]
                assert not errors,(label,errors)
                if shots[0]!=shots[1]:
                    for side,shot in zip(('base','candidate'),shots):
                        (OUT/f'{label}-{side}.png').write_bytes(shot)
                    ctx=browser.new_context()
                    try:
                        compare_pixels(ctx,shots)
                    finally:
                        ctx.close()
                cases.append(label)
    except Exception:
        pages[1].screenshot(path=OUT/'failure.png')
        print('Failed',label,errors)
        raise
    finally:
        for p in pages:
            p.context.close()
    print(lang,theme,len(cases),'pixel comparisons passed',flush=True)
    return cases


if __name__=='__main__':
    OUT.mkdir(parents=True,exist_ok=True)
    assert set(entries()['dialog'])==DIALOGS.keys()
    languages=re.findall(r"[{,]'?([a-zA-Z-]+)'?:",read('src/language.js').splitlines()[1])
    assert len(set(languages))==len(languages)>=8
    if 'VISUAL_SHARD' in os.environ:
        shard=int(os.environ['VISUAL_SHARD'])
        assert shard in (0,1)
        languages=languages[shard::2]
    baseline=visual_reference(BASE)
    # The offline status now explicitly says task changes are manual. Keep the
    # pinned layout and every other string, including the full dialog, under comparison.
    for old_label, new_label in [('本机浏览器 · 规则整理','本机浏览器 · 手动更新待办'),
                                 ('Browser storage · Rules','Browser storage · Manual task updates')]:
        assert baseline.count(old_label.encode()) == 1
        baseline=baseline.replace(old_label.encode(),new_label.encode())
    candidate=Path('dist/index.html').read_bytes()
    passed=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'))
        for lang in sys.argv[1:] or languages:
            for theme in ('light','dark'):
                passed.extend(compare(browser,lang,theme,baseline,candidate))
                (OUT/'comparisons.json').write_text(json.dumps(passed,indent=2))
        browser.close()

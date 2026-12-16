"""Build only a disposable, offline-capable sample workspace for GitHub Pages."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSP = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
       "img-src data: blob:; connect-src 'none'; base-uri 'none'; form-action 'none'")
BOOT = """
globalThis.workstrandDemo = true
// Only recognize language, appearance and the fixed sample scenario. Never share browser storage with other Pages apps.
const preferences = new Map()
const demoParams = new URLSearchParams(location.search)
// Two saved rows from a single fictional draft. No live model or user input.
if (demoParams.get('journal') === '1') {
  globalThis.workstrandDemoRows = (day,t) => {
    const notes = [
      [t('云雀','Skylark'),t('需求调研','Requirements'),
       t('星桥小组讨论了图纸转换，决定先做自动标注。','The design team discussed drawing conversion and chose auto-labeling.'),
       t('自动标注','auto-labeling'),t('优先验证','First trial')],
      [t('松塔','Pine'),t('研发进展','Engineering update'),
       t('白帆小组完成第二轮冷却循环测试。','The lab completed its second cooling cycle test.'),
       t('第二轮冷却循环测试','second cooling cycle test'),t('完成项','Completed')]
    ]
    return notes.map(([p,template,title,evidence,key],index)=>({
      id:'journal-demo-'+index,day,time:index?'17:29':'17:30',p,title,body:'',wiki:false,demo:true,
      captureMode:'semantic',organised:{batch:'journal-demo',index,count:2,raw:title+(index?'':'\\n'),
        template,fields:{[key]:evidence},facts:[],evidence,corrected:index===1,sources:[]}
    }))
  }
}
const language = demoParams.get('lang')
const demoTheme = demoParams.get('theme')
if (['light','dark'].includes(demoTheme)) preferences.set('wsTheme', demoTheme)
if (language) preferences.set('workstrand.language', language)
const demoStorage = {
  getItem: key => preferences.get(key) || null,
  setItem: (key, value) => {
    preferences.set(key, value)
    if (key === 'workstrand.language' || key === 'wsTheme') {
      const params = new URLSearchParams()
      if (preferences.has('workstrand.language')) params.set('lang', preferences.get('workstrand.language'))
      if (preferences.has('wsTheme')) params.set('theme', preferences.get('wsTheme'))
      if (globalThis.workstrandDemoRows) params.set('journal', '1')
      history.replaceState(null, '', '?' + params)
    }
  },
  removeItem: key => preferences.delete(key)
}
"""


def build():
    page = (ROOT / 'dist/index.html').read_text(encoding='utf-8')
    page = page.replace('localStorage', 'demoStorage').replace('sessionStorage', 'demoStorage')
    assert 'if(globalThis.workstrandDemo){practice=true;data=sampleWorkspace()' in page
    head = '<meta charset=utf-8>'
    assert page.count(head) == 1
    page = page.replace(head, head + f'<meta http-equiv="Content-Security-Policy" content="{CSP}">'
                        + '<script>' + BOOT + '</script>')
    folder = ROOT / 'dist/demo'
    folder.mkdir(exist_ok=True)
    (folder / 'index.html').write_text(page, encoding='utf-8')


if __name__ == '__main__':
    build()

"""Build only a disposable, offline-capable sample workspace for GitHub Pages."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSP = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
       "img-src data: blob:; connect-src 'none'; base-uri 'none'; form-action 'none'")
BOOT = """
globalThis.workstrandDemo = true
// Use the URL only for language and appearance. Never share browser storage with other Pages apps.
const preferences = new Map()
const demoParams = new URLSearchParams(location.search)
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

from pathlib import Path
import re,json
base=Path(__file__).resolve().parents[1]
src=base/'src'
html=(src/'shell.html').read_text(encoding='utf8')
for mark,file in [('/* WORKSPACE */','workspace.js'),('/* WORKSPACE_CSS */','workspace.css')]:
    html=html.replace(mark,(src/file).read_text(encoding='utf8'))
head,body=html.split('<script>')
body=body.split('</script>')[0]
def keep(line):
    return any(k in line for k in ['if(/','let k=/','t.match(/','t.split(/','let people=[','const enKind='])
def transform(js,mapping):
    def tr(line):
        if keep(line) and not line.startswith('function ask('):return line
        if line.startswith('function ask('):return line.replace('请输入问题或关键词',mapping.get('请输入问题或关键词','请输入问题或关键词'))
        return pattern.sub(lambda m:mapping.get(m.group(),m.group()),line)
    return '\n'.join(tr(line) for line in js.splitlines())
pattern=re.compile(r'[\u4e00-\u9fff，。、：；！？「」（）…]+')

catalog=json.loads((src/'en.json').read_text(encoding='utf8'))
en=transform(body,catalog)
left=[l[:80] for l in en.splitlines() if not keep(l) and re.search('[一-龥]',l.replace('中文',''))]
if left: raise ValueError('Missing English translation: '+str(left))
extra='\n'.join((src/name).read_text(encoding='utf8') for name in ['events.js','ontology.js','attention.js','memory.js','interactions.js','decisions.js','intelligence.js','bridge.js'])
policy=(base/'backend/capture.json').read_text(encoding='utf8')
extra='globalThis.workstrandCapture='+json.dumps(json.loads(policy),ensure_ascii=False)+';\n'+extra
body=body.replace('\ninit()','\n'+extra+'\ninit()')
en=en.replace('\ninit()','\n'+extra+'\ninit()')
from workstrand import analyze
sample = analyze(json.loads((base/'examples/impact.json').read_text(encoding='utf8')), 'Pilot', '2026-12-08', changed='Scope')
sample_zh = analyze(json.loads((base/'examples/impact.zh.json').read_text(encoding='utf8')), '试点', '2026-12-08', changed='测试范围')
loader="""
const appScript=document.createElement('script')
appScript.textContent=document.getElementById(english?'en-app':'zh-app').textContent
document.body.appendChild(appScript)
"""
def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError('Duplicate translation')
    return dict(pairs)
tables={key:json.loads((base/'locales'/(key+'.json')).read_text(encoding='utf8'),object_pairs_hook=unique)
        for key in ['zh-TW','ja','ko','de','fr','es']}
for name,table in tables.items():
    if set(table)!=set(tables['ja']) or not all(isinstance(v,str) and v.strip() for v in table.values()):
        raise ValueError('Incomplete core catalog: '+name)
loader='const catalogs='+json.dumps(tables,ensure_ascii=False).replace('<',r'\u003c')+';\n'+(src/'language.js').read_text(encoding='utf8')+loader
loader='globalThis.impactExample='+json.dumps({'en':sample,'zh':sample_zh},ensure_ascii=False).replace('<',r'\u003c')+';\n'+loader
head=head.replace('</style>',(src/'design.css').read_text(encoding='utf8')+(src/'progress.css').read_text(encoding='utf8')+'</style>')
bundle=(src/'ui.bundle.js').read_text(encoding='utf8')
compiled=head+'<script>'+bundle+'</script>'+'<script type="text/plain" id="zh-app">'+body+'</script><script type="text/plain" id="en-app">'+en+'</script><script>'+loader+'</script></html>'
(base/'dist').mkdir(exist_ok=True)
(base/'dist'/'index.html').write_text(compiled,encoding='utf8')

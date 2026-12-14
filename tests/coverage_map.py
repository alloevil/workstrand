"""Fail on product entry drift. A test association alone is not execution proof."""
import ast
import re
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def read(path):
    return (ROOT/path).read_text(encoding='utf8')


def entries():
    products=re.findall(r"\badd\('([\w-]+)'",read('src/progress.ts'))
    assert len(products)==len(set(products))>0
    pages=re.search(r'\[([\d,]+)\]\.map\(n=><button key=\{n\}',read('src/Journal.tsx'))[1].split(',')
    dialogs=set(re.findall(r"""(?:case\s+|w\.type===)['"]([\w-]+)""",read('src/Dialogs.tsx')))
    js=read('src/shell.html')+'\n'.join(p.read_text('utf8') for p in (ROOT/'src').glob('*.js') if 'bundle' not in p.name)
    assert dialogs==set(re.findall(r"""openDialog\(['"]([\w-]+)""",js))
    routes=set()
    for n in ast.walk(ast.parse(read('server.py'))):
        if isinstance(n,ast.Compare) and ast.unparse(n.left) in ('path','self.path'):
            routes.update(s.value for s in ast.walk(n) if isinstance(s,ast.Constant)
                          and isinstance(s.value,str) and s.value.startswith('/'))
    return {'product':products,'page':pages,'dialog':sorted(dialogs),'api':sorted(routes)}


def check(doc):
    found={}
    for key,name,test in re.findall(r'^\| ([a-z]+\.[^ ]+) \| ([^|]+) \| ([^|]+) \|$',doc,re.M):
        assert key not in found and (ROOT/'tests'/test).is_file(),(key,test)
        found[key]=name
    expected={kind+'.'+key for kind,keys in entries().items() for key in keys}
    assert expected==found.keys(),expected.symmetric_difference(found)
    return len(found)


if __name__=='__main__':
    doc=read('docs/COVERAGE.md')
    print(check(doc),'mapped entries')
    for change in [doc.replace('| page.0 ','| page.99 '),doc.replace('browser_qa.py','missing.py')]:
        try:
            check(change)
        except AssertionError:
            continue
        raise AssertionError('Failed to detect map drift')

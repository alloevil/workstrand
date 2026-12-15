"""Fail on product entry drift. A test association alone is not execution proof."""
import ast
import random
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


# Each dialog is credited only after the enclosing scenario returns successfully.
SCENARIOS={
    'journeys':'follow link review source',
    'capture':'brief copy data dates help past project setup template vault',
    'reports':'reports synthesis',
    'exercise':'data search',
}
CASES={
    'product.timeline':'test_capture.py#test_work_history',
    'product.win':'test_service.py#exercise',
    'product.fusion':'test_v15.py#test_all_pairs',
    'product.react':'browser_qa.py#demo',
    'product.semantic':'test_upgrade.py#test_calibration',
    'product.journal':'browser_qa.py#exercise',
    'product.overview':'browser_qa.py#demo',
    'product.doc':'browser_qa.py#journeys',
    'product.people':'test_upgrade.py#test_identity_replay',
    'product.reviews':'test_desk.py#test_structured_review',
    'product.history':'test_reliability.py#test_history',
    'product.assistant':'test_upgrade.py#test_search',
    'product.runtime':'test_upgrade.py#test_plus',
    'product.sag':'test_desk.py#test_sag',
    'product.impact':'test_ontology.py#test_scope_and_evidence',
    'product.context':'test_mcp_ontology.py#main',
    'product.release':'test_service.py#exercise',
    **{'product.'+key:'test_'+name for key,name in zip(
        'curation intents signals topics ontology dates brief language'.split(),
        'curation.mjs links.mjs progress.mjs graph.js temporal.mjs events.js memory.js locale.js'.split(),strict=True)},
    'product.platform':'test_service.py#exercise',
}


def targets():
    inventory=entries()
    dialogs={}
    for case,keys in SCENARIOS.items():
        file='browser_qa.py' if case in ('journeys','exercise') else 'dialog_checks.py'
        for key in keys.split():
            dialogs['dialog.'+key]=file+'#'+('backups' if key in ('vault','dates') else case)
    return {**CASES,**dialogs,**{'page.'+k:'browser_qa.py#demo' for k in inventory['page']},
            **{'api.'+k:'resilience.py#verify' for k in inventory['api']}}


def has_assertion(target,source):
    file,_,symbol=target.partition('#')
    if not symbol:
        # A static sanity check backed by real strict-assert counters in CI.
        for expr in re.findall(r'^\s*assert(?:\.\w+)?\((.+)\)\s*;?\s*$',source,re.M):
            first,_,rest=expr.partition(',')
            if first.strip()==rest.strip():
                continue
            bare=re.sub(r"""(['"`]).*?\1|\b(?:true|false|null|undefined|NaN)\b""",'',first)
            if re.search(r'[a-zA-Z_$]',bare):
                return True
        return False
    funcs=[f for f in ast.walk(ast.parse(source)) if isinstance(f,(ast.FunctionDef,ast.AsyncFunctionDef))
           and f.name==symbol]
    if len(funcs)!=1:
        return False
    for n in ast.walk(funcs[0]):
        if isinstance(n,ast.Assert):
            expr=n.test
            if isinstance(expr,ast.Compare) and len(expr.ops)==1 and ast.dump(expr.left)==ast.dump(expr.comparators[0]):
                continue
        elif isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute):
            if n.func.attr.startswith(('to_','not_to_')) and isinstance(n.func.value,ast.Call):
                return True
            if not n.func.attr.startswith('assert') or not n.args:
                continue
            if len(n.args)>1 and ast.dump(n.args[0])==ast.dump(n.args[1]):
                continue
            expr=n.args[0]
        else:
            continue
        if any(isinstance(item,(ast.Name,ast.Call)) for item in ast.walk(expr)):
            return True
    return False


def replay(actions,seed,steps):
    """Independently reconstruct each seed and compare downloaded notes per step."""
    assert type(actions) is list and len(actions)==steps and steps>=9
    rng=random.Random(seed)
    live,deleted,ids={},{},{}
    prefix='add add edit cancel delete restore draft reload search'.split()
    for i,item in enumerate(actions):
        choices=['add','draft','reload']
        if deleted:
            choices.append('restore')
        if live:
            choices.extend(['edit','delete','cancel','search'])
        op=prefix[i] if i<len(prefix) else rng.choice(choices)
        key=rng.choice(sorted(live)) if live else ''
        if op=='add':
            key=f'#QA item-{i:03d}'
            live[key]='合成内容 '+str(i)
        elif op=='delete':
            deleted[key]=live.pop(key)
            if len(deleted)>30:
                del deleted[next(iter(deleted))]
        elif op=='restore':
            key,live_body=deleted.popitem()
            live[key]=live_body
        elif op=='edit':
            live[key]=f'变更 {i} 中文 🧪'
        assert isinstance(item,list) and len(item)==3 and item[:2]==[op,key],(i,op,key)
        rows=item[2]
        assert isinstance(rows,list) and len(rows)==len(live)
        seen=set()
        for row in rows:
            assert isinstance(row,list) and len(row)==3 and all(isinstance(v,str) for v in row)
            title,body,uid=row
            assert title in live and title not in seen and body==live[title] and uid
            seen.add(title)
            assert ids.setdefault(title,uid)==uid
        assert len(set(ids.values()))==len(ids)


def mapping(doc):
    found={}
    for key,name,test in re.findall(r'^\| ([a-z]+\.[^ ]+) \| ([^|]+) \| ([^|]+) \|$',doc,re.M):
        assert key not in found,key
        found[key]=(name,test)
    return found


def check(doc,reader=read):
    found=mapping(doc)
    expected={kind+'.'+key for kind,keys in entries().items() for key in keys}
    assert expected==found.keys(),expected.symmetric_difference(found)
    assert {k:v[1] for k,v in found.items()}==targets(),'Wrong test binding'
    for target in set(targets().values()):
        assert has_assertion(target,reader('tests/'+target.split('#')[0])),target
    return len(found)


def validate_browser(report,engine,seed,steps,published=False):
    assert report['engine']==engine and report['seed']==seed and report['errors']==[]
    names=mapping(read('docs/COVERAGE.md'))
    pages=entries()['page']
    expected=[(width,k,names['page.'+k][0]) for width in (1366,390) for k in pages]
    assert [tuple(x) for x in report['pages']]==expected,report['pages']
    assert len(report['demo'])==30
    order=[x[2] for x in expected[:len(pages)]]
    random.Random(seed).shuffle(order)
    for i,item in enumerate(report['demo']):
        assert isinstance(item,list)
        if i%3==0:
            assert item==['navigate',order[i//3]]
        else:
            assert item==['escape'] or (len(item)==2 and item[0]=='click' and isinstance(item[1],str))
    if not published:
        replay(report['workspace'],seed,steps)
        assert report['dialogs']=={k:v.split() for k,v in SCENARIOS.items()},report['dialogs']
        assert set(entries()['dialog'])=={x for kinds in report['dialogs'].values() for x in kinds}


def rejected(f):
    try:
        f()
    except AssertionError:
        return
    raise AssertionError('Invalid evidence passed')


if __name__=='__main__':
    if not __debug__:
        sys.exit('Do not disable test assertions')
    doc=read('docs/COVERAGE.md')
    print(check(doc),'mapped entries')
    rejected(lambda:check(doc.replace('| page.0 ','| page.99 ')))
    rejected(lambda:check(doc.replace('browser_qa.py#demo','browser_qa.py#exercise')))
    for name in ['browser_qa.py','dialog_checks.py','test_graph.js']:
        rejected(lambda:check(doc,lambda f:'' if f=='tests/'+name else read(f)))

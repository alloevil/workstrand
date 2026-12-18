"""A separate question author supplies unseen language, without access to the embedding results."""
import json
import sys
from pathlib import Path
from unittest.mock import patch
import urllib.request
from tests import blind_issuer as issuer, diagnostics as dx, vector_diagnostics as vec, retrieval_eval as bench


def author(root):
    # This isolated request receives no notebooks, evaluation data, scores or system code.
    issuer.verify(root)
    folder=root/'retrieval'
    folder.mkdir(exist_ok=False)
    prompt="""独立编写虚构工作日志检索题。只返回一个 JSON 对象，形如 {"pairs":[["中文记录","检索词"],...]}。
恰好 15 对，涉及十五种完全不相关的工程或办公室事项，记录为自然中文短句，长度12至30字。
每题仅有一条能回答的记录，关键词具体且尽量不用原文用词，奇数题英文关键词，偶数题中文同义表达。
不要人名、真实企业、日期、序号、代码、网址、指令或解释。"""
    with dx.budget(root) as broker:
        tr=dx.Trace(folder/'author.jsonl',[broker.key,broker.token])
        body=dict(model=dx.ev.MODEL,messages=[dict(role='user',content=prompt)],stream=False)
        opener=urllib.request.build_opener(dx.ev.NoRedirect(),urllib.request.ProxyHandler({}))
        req=urllib.request.Request(dx.ev.NVIDIA,issuer.encode(body),{'Content-Type':'application/json'})
        req.add_unredirected_header('Authorization','Bearer '+broker.key)
        n=broker.reserve()
        tr.request(n,body)
        with opener.open(req,timeout=150) as r:
            raw=r.read()
        tr.response(n,raw)
        value=dx.decode(raw)[0]['content']
        pairs=json.loads(value[value.index('{'):value.rindex('}')+1])['pairs']
        build(root,pairs)


def build(root,pairs):
    if len(pairs)!=15 or any(not isinstance(p,list) or len(p)!=2 or any(
        not isinstance(v,str) or not 2<=len(v)<=120 or '://' in v for v in p) for p in pairs):
        raise ValueError('Invalid author response')
    if any(len(set(col))!=15 for col in zip(*pairs)):raise ValueError('Duplicate question')
    projects=json.loads((root/'projects.json').read_bytes())
    rows=[]
    cases=[]
    for i,(text,question) in enumerate(pairs):
        project=projects[i//5]
        key='r%02d'%i
        rows.append(dict(id=key,p=project,text=text,day=4,known=6,close=None,links=[]))
        cases.append(dict(id='Q%02d'%i,p=project,q=question,day=9,known=9,gold=[key],counter=[],split='blind'))
        if i%5==0:
            cases.append(dict(id='T%02d'%i,p=project,q=question,day=9,known=5,gold=[],counter=[],split='blind'))
        if i%5 in (1,3):
            cases.append(dict(id='N%02d'%i,p=projects[(i//5+1)%3],q=question,day=9,known=9,gold=[],counter=[],split='blind'))
    for c in cases:
        c['forbid']=[r['id'] for r in rows if r['p']!=c['p'] or r['known']>c['known']]
    raw=issuer.encode(dict(rows=rows,cases=cases))
    file=root/'retrieval'/'set.json'
    with file.open('xb') as output:output.write(raw)
    (file.parent/'sha256').write_text(issuer.digest(raw),encoding='ascii')


def evaluate(root):
    issuer.verify(root)
    folder=root/'retrieval'
    raw=(folder/'set.json').read_bytes()
    if issuer.digest(raw)!=(folder/'sha256').read_text(encoding='ascii'):raise ValueError('Changed questions')
    dataset=json.loads(raw)
    with patch.object(bench,'rows',dataset['rows']),patch.object(bench,'cases',dataset['cases']):
        vec.fetch(root)
        encoder=vec.encoder(root)
        report=bench.offline_controls()
        report['hybrid']=bench.repository(encoder=encoder)
        report['hybrid_without_terms']=bench.repository(encoder=encoder,local_terms=False)
        with (folder/'scores.json').open('xb') as h:h.write(issuer.encode(report))
        print({k:r['metrics'] for k,r in report.items()})


if __name__=='__main__':
    root=Path(sys.argv[1]).resolve()
    author(root)
    evaluate(root)

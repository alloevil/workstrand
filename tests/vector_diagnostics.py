"""Authorized synthetic corpus only. Compute each query/passage once before scoring."""
import json
import math
from pathlib import Path
import urllib.request
from tests import diagnostics as dx, retrieval_eval as bench

MODEL='nvidia/nemotron-3.5-embed-8b'


def fetch(root):
    opener=urllib.request.build_opener(dx.ev.NoRedirect(),urllib.request.ProxyHandler({}))
    with dx.budget(root) as broker:
        for role,inputs in [('passage',[r['p']+'\n'+r['text']+'\n' for r in bench.rows]),
                            ('query',[r['q'] for r in bench.cases])]:
            path=root/(role+'.json')
            if path.exists():
                continue
            inputs=list(dict.fromkeys(inputs))
            packet=dict(model=MODEL,input=inputs,input_type=role,encoding_format='float',truncate='END')
            req=urllib.request.Request('https://integrate.api.nvidia.com/v1/embeddings',
                    json.dumps(packet).encode(),{'Content-Type':'application/json'})
            req.add_unredirected_header('Authorization','Bearer '+broker.key)
            n=broker.reserve()
            try:
                with opener.open(req,timeout=80) as resp:
                    vectors=sorted(json.load(resp)['data'],key=lambda r:r['index'])
            except urllib.error.HTTPError as exc:
                print(exc.code,exc.read(400).decode(errors='replace').replace(broker.key,'[redacted]'))
                raise SystemExit(1)
            if [v['index'] for v in vectors]!=list(range(len(inputs))):
                raise ValueError('Vector order')
            table={}
            for text,item in zip(inputs,vectors):
                vec=item['embedding']
                length=math.hypot(*vec)
                if not length or not math.isfinite(length):
                    raise ValueError('Vector norm')
                table[text]=[v/length for v in vec]
            path.write_text(json.dumps(dict(model=MODEL,attempt=n,vectors=table)),encoding='utf8')
            print(role,len(table),'attempt',n,flush=True)


def encoder(root):
    tables={}
    for role in ('passage','query'):
        cache=json.loads((root/(role+'.json')).read_text(encoding='utf8'))
        if cache['model']!=MODEL:
            raise ValueError('Embedding cache model mismatch')
        tables[role]=cache['vectors']
    def encode(texts,opt,*,purpose):
        return [tables[purpose][t] for t in texts]
    encode.model=MODEL
    return encode


def calibration(encode):
    """Measure vector-only micro F1 on development rows, without access to other labels."""
    scores=[]
    for cut in (.18,.20,.25,.30,.35):
        tp=fp=fn=0
        for case in bench.cases:
            if case['split']!='dev':
                continue
            q=encode([case['q']],None,purpose='query')[0]
            predicted=set()
            for row in bench.rows:
                if row['p']!=case['p'] or row['id'] in case['forbid']:
                    continue
                vec=encode([row['p']+chr(10)+row['text']+chr(10)],None,purpose='passage')[0]
                if sum(a*b for a,b in zip(q,vec))>cut:
                    predicted.add(row['id'])
            gold=set(case['gold'])
            tp+=len(gold&predicted)
            fp+=len(predicted-gold)
            fn+=len(gold-predicted)
        scores.append(dict(threshold=cut,tp=tp,fp=fp,fn=fn,f1=round(2*tp/(2*tp+fp+fn),4)))
    return scores


if __name__=='__main__':
    import sys
    root=Path(sys.argv[1])
    if root.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError('Keep evaluations outside the repository')
    if not all((root/(k+'.json')).exists() for k in ('passage','query')):
        fetch(root)
    report=bench.repository(encoder=encoder(root))
    report.update(calibration=calibration(encoder(root)),model=MODEL)
    (root/'retrieval.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    print(report['metrics'])

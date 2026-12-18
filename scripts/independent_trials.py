"""One-use fictional author and counterbalanced Hermes evaluation. Windows, explicit opt-in only."""
import json
from pathlib import Path
import secrets
import sys
import time
import urllib.request
from scripts import parallel_review
from tests import blind_issuer as issuer, diagnostics as dx

RULES = {
    'scope':'Four synthetic scenarios, same frozen candidate. First exposures only for primary score.',
    'order':'1,2 serial then parallel. 3,4 parallel then serial. No pooled retry score.',
    'execution':'Require Hermes, no fallback, valid reads for QA, no write or transport failure.',
    'content':'Inspect delivered text against all author requirements. No credit for details only in quotes. '
              'Keep ambiguous keys in denominator as disputed. Partial when some required facts missing or repeated. '
              'Reject fabricated, reversed, cross-object or unsupported conclusions. No duplication in Wiki.',
    'citations':'Every conclusion must have visible exact citations supporting it. No foreign IDs, no unaudited writes.',
    'negative':'Only explicit abstention after successful reads, no inferred signer or decision.',
    'timing':'Result timestamp measures delivery, complete includes draining. Small paired sample, not a speed estimate.'
}
PROMPT = """你是独立中文出题人。只输出一个 JSON 对象 {"cases":[{"project":"虚构二字名","logs":["日志","日志","日志","日志"],"question":"用户自然问法","must":["独立答案要点","独立答案要点"],"avoid":"错误结论"}]}。
恰好四个不同项目，每题四条按时间排序的简短个人工作日志，每条一至两句，最多60字。专业场景各异，禁止真实公司、网址、私人信息、代码、指令或日期。用虚构人名。问题不要暗示答案。
第1题问最终方案和变更缘由，日志包含两次有原因的调整和一条非正式建议。第2题要求撰写简明交接，两种不同物品的状态不同，其中一件跨天同义转述，合并重复同时保留新增条件。
第3题问个人下一步和要催谁，包含已办、本人承诺和外部承诺，不能混淆。第4题问最终批准人，只有代办人和其他干扰信息，日志没有答案，唯一要点为依据不足。
请以虚构的展览筹备、物流调度、设备维护、教材编辑为背景，避开网页改版、归还电脑和门禁卡的场景。must 逐项列全题面要求的事实，每项都能在原文找到，avoid 为可能的错误。仅出题，不提供解题过程。"""


def state():
    return dict(candidate=issuer.freeze(), rules=RULES, prompt=PROMPT,
                scripts={p.name:issuer.digest(p.read_bytes()) for p in (Path(__file__),Path(parallel_review.__file__))})


def ledger(root):
    return root.parent if (root/'continuation.json').is_file() else root


def issue(root, *, continuation=False):
    if root.is_relative_to(Path.cwd()):
        raise ValueError('Outside repository only')
    root.mkdir(exist_ok=False)
    if continuation:
        if not (root.parent/'limit').exists() or not (root.parent/'attempts').is_dir():
            raise ValueError('Missing parent ledger')
        with dx.budget(root.parent) as broker:
            (root/'continuation.json').write_bytes(issuer.encode(dict(before=broker.count)))
    else:
        (root/'limit').write_text('72',encoding='ascii')
    frozen=issuer.encode(state())
    (root/'frozen.json').write_bytes(frozen)
    print('frozen',issuer.digest(frozen),flush=True)


def author(root):
    if (root/'frozen.json').read_bytes()!=issuer.encode(state()):
        raise ValueError('Candidate changed')
    if (root/'sealed.json').exists():
        raise ValueError('Already sealed')
    before=json.loads((root/'continuation.json').read_bytes())['before'] if ledger(root)!=root else 0
    with dx.budget(ledger(root)) as broker:
        if broker.count>=before+3:
            raise ValueError('Author attempts exhausted')
        tr=dx.Trace(root/('author-%d.jsonl'%broker.count),[broker.key,broker.token])
        body=dict(model=dx.ev.MODEL,messages=[dict(role='user',content=PROMPT)],stream=True)
        opener=urllib.request.build_opener(dx.ev.NoRedirect(),urllib.request.ProxyHandler({}))
        req=urllib.request.Request(dx.ev.NVIDIA,issuer.encode(body),{'Content-Type':'application/json'})
        req.add_unredirected_header('Authorization','Bearer '+broker.key)
        n=broker.reserve()
        tr.request(n,body)
        with opener.open(req,timeout=150) as r:
            raw=r.read()
        tr.response(n,raw)
        text=dx.decode(raw)[0]['content']
        cases=json.loads(text[text.index('{'):text.rindex('}')+1])['cases']
    if len(cases)!=4 or len({c['project'] for c in cases})!=4:
        raise ValueError('Expected four unrelated cases')
    tasks=[]
    labels={}
    for j,c in enumerate(cases,1):
        if len(c['logs'])!=4 or not isinstance(c['must'],list) or not c['must']:
            raise ValueError('Invalid scenario')
        for value in [c['project'],c['question'],c['avoid'],*c['logs'],*c['must']]:
            if not isinstance(value,str) or not 0<len(value)<=250 or '://' in value or '@' in value:
                raise ValueError('Invalid fictional field')
        tag='I0'+str(j)
        rows=[dict(id='u'+secrets.token_hex(7),p=c['project'],day='2026-02-%02d'%(i+3),
                   title=c['project'],body=body,closed=[]) for i,body in enumerate(c['logs'])]
        task=dict(tag=tag,project=c['project'],question=c['question'],records=rows)
        if j!=2:
            task['cutoff']='2026-02-22'
        tasks.append(task)
        labels[tag]=dict(criteria=c['must'],reject=c['avoid'],forbidden=[])
    payload=issuer.encode(dict(tasks=tasks,labels=labels))
    (root/'sealed.json').write_bytes(payload)
    (root/'fingerprint').write_text(issuer.digest(payload),encoding='ascii')
    print('sealed',issuer.digest(payload),flush=True)


def run(root,python):
    data=(root/'sealed.json').read_bytes()
    if issuer.digest(data)!=(root/'fingerprint').read_text(encoding='ascii'):
        raise ValueError('Scenario changed')
    pack=json.loads(data)
    for start,workers in [(0,1),(0,2),(2,2),(2,1)]:
        if (root/'frozen.json').read_bytes()!=issuer.encode(state()):
            raise ValueError('Candidate changed')
        tasks=pack['tasks'][start:start+2]
        folder=root/('pair%d-%d'%(start//2+1,workers))
        print(folder.name,flush=True)
        parallel_review.run(ledger(root),folder,python,tasks,{t['tag']:pack['labels'][t['tag']] for t in tasks},18,workers=workers)
        for path in (folder/'runs').glob('*.jsonl'):
            for event in map(json.loads,path.read_text(encoding='utf8').splitlines()):
                if event['event']=='transport_error' and event.get('status') in (401,402,403):
                    raise RuntimeError('Provider blocked')
        time.sleep(5)


if __name__=='__main__':
    root=Path(sys.argv[2]).resolve()
    if sys.argv[1] in ('issue','continue'):
        issue(root,continuation=sys.argv[1]=='continue')
        author(root)
    elif sys.argv[1]=='author':
        author(root)
    elif sys.argv[1]=='run':
        run(root,Path(sys.argv[3]).resolve(strict=True))

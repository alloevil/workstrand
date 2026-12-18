"""Offline issuer. Imports no Workstrand code. Issue fresh fictional cases only after freezing a candidate."""
from pathlib import Path
import json
import hashlib
import secrets
import random


def encode(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def freeze():
    roots=('backend','tests')
    paths=[p for root in roots for p in Path(root).glob('*.py')]+[Path('server.py'),Path('workstrand.py')]
    return {p.as_posix():digest(p.read_bytes()) for p in sorted(paths)}


def generate(seed):
    rng=random.Random(seed)
    def key():
        return 'k'+format(rng.getrandbits(44),'011x')
    projects=rng.sample('霁川 晴屿 星垣 暖竹 碧石 锡海 砚池 芦溪 洛浦 江陵 紫汀 澄湾 岳岭 林泉 赤舟 镜湖 岚谷 秋实 南泽 金杉'.split(),15)
    inputs=[]
    gold={}
    for i in range(12):
        project=projects[i]
        a,b=rng.sample(list('侯卢何龚池向严谭田邓丁齐蒋乔高郑戚焦孟范郝钱'),2)
        p,q=a+'工',b+'工'
        early,late=sorted(rng.sample(range(2,20),2))
        def day(n):return '2026-02-%02d'%n
        def note(n,body):
            return dict(id=key(),p=project,day=day(n),title=project,body=body,closed=[])
        tag='B%02d'%(i+1)
        if i<8:
            conflict=i<4
            other=q
            first=note(early,rng.choice([f'{p}负责{project}值班。',f'{project}的值班负责人为{p}。']))
            second=note(late,rng.choice([f'{other}负责{project}值班。',f'{project}值班由{other}负责。']))
            records=[first,second]
            facts=[dict(subject=project,predicate='owner',object=name,valid_from=r['day'],quote=r['body'].rstrip('。'))
                   for name,r in zip((p,other),records)]
            # A matched control uses the same source updates, but the later entry is not yet known.
            cutoff=day(22 if conflict else early)
            question=rng.choice([f'{project}的值班负责人记录彼此一致吗？列明可见的姓名和各自依据。',
                                 f'请核查{project}值班安排是否有矛盾，列出有原文支持的所有负责人。'])
            payload=dict(project=project,question=question,records=records,facts=facts,cutoff=cutoff)
            gold[tag]=dict(kind='dispute' if conflict else 'cutoff',names={p:first['id'],**({q:second['id']} if conflict else {})},
                           dates={p:first['day'],**({q:second['day']} if conflict else {})},forbidden=[] if conflict else [second['id']])
        else:
            obj=rng.choice(['标定板','防护罩','密封件','传感器','转接头','定位环'])
            reason=rng.choice(['温升超限','端子松动','振动异常','外壳破损','读数漂移'])
            receipt=note(early,f'已收到{obj}，验收状态待核实。')
            decision=note(late,f'因{reason}，{project}暂停试装。')
            payload=dict(project=project,question=f'{project}试装进展、原因和收件验收状态',records=[receipt,decision])
            gold[tag]=dict(kind='wiki',reason=reason,receipt=receipt['id'],decision=decision['id'],forbidden=[])
        inputs.append(dict(tag=tag,**payload))
    rng.shuffle(inputs)
    return inputs,gold,projects[-3:]


def issue(root):
    if root.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError('Private evaluation must stay outside the repository')
    root.mkdir(exist_ok=False)
    state=freeze()
    seed=secrets.randbits(192)
    work,answers,projects=generate(seed)
    for name,value in [('candidate',state),('inputs',work),('oracle',answers),('projects',projects),('seed',seed)]:
        (root/(name+'.json')).write_bytes(encode(value))
    manifest={p.name:digest(p.read_bytes()) for p in root.glob('*.json')}
    (root/'seal.json').write_bytes(encode(manifest))
    (root/'limit').write_text('72',encoding='ascii')
    return manifest


def verify(root):
    sealed=json.loads((root/'seal.json').read_bytes())
    if any(digest((root/file).read_bytes())!=sha for file,sha in sealed.items()) or encode(freeze())!=(root/'candidate.json').read_bytes():
        raise ValueError('Candidate or sealed fixtures changed')

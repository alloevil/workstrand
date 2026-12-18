"""Synthetic tests only. Never use workspace notes as probes."""
import json
from . import runtime_agent


def check(s):
    out={'json':False,'tools':False}
    try:
        out['json']=json.loads(s.chat('Return JSON only.', 'Return {"ok":true}'))=={'ok':True}
    except (ValueError, OSError, RuntimeError):
        pass
    def probe(name,args):
        if name!='probe' or args!={'num':7}:
            raise ValueError('Invalid probe')
        out['tools']=True
        return {'ok':True}
    schema=dict(name='probe',description='Return test value',parameters=dict(type='object',
                properties=dict(num=dict(type='integer')),required=['num'],additionalProperties=False))
    try:
        runtime_agent.run_hermes(s,'Use the provided tool.', 'Call probe with num=7.',[schema],probe)
    except (ValueError,OSError,RuntimeError):
        out['tools']=False
    return out


def calibration(s):
    """A single request with invented data only. Evaluate proposed groups, not extraction."""
    from backend.fusion import reconcile
    claims=[
        '12 月 1 日已完成常见问题页试验。','12 月 2 日评审结论为通过。','12 月 3 日负责人为甲。','计划下周启动试点。',
        '12 月 2 日评审结论为未通过。','12 月 4 日负责人改为乙。','常见问题页测试于 12 月 1 日结束。','本周试点已经启动。'
    ]
    records=[dict(id=str(i),p='Test',day='2026-12-09') for i in range(len(claims))]
    items=[dict(text=v,refs=[dict(id=str(i),quote=v)]) for i,v in enumerate(claims)]
    output,report=reconcile(s,items,[{1+i//4} for i in range(len(items))],records,False)
    if report['status']!='done':
        return dict(available=False)
    groups={}
    for o in output:
        if o.get('conflict'):
            groups.setdefault(o['conflict'],set()).update(r['id'] for r in o['refs'])
    singles={o['refs'][0]['id'] for o in output if not o.get('variants') and not o.get('conflict')}
    return dict(available=True,
                same=any(o.get('variants') and {r['id'] for r in o['refs']}=={'0','6'} for o in output),
                clash={'1','4'} in groups.values(),change={'2','5'}<=singles,plan={'3','7'}<=singles)

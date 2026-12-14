"""Synthetic tests only. Never use workspace notes as probes."""
import json,urllib.request
def check(s):
    def test(payload):
        headers={'Content-Type':'application/json'}
        if s.opt('MODEL_KEY'):
            headers['Authorization']='Bearer '+s.opt('MODEL_KEY')
        raw=json.dumps(dict(model=s.opt('MODEL_NAME'),**payload)).encode()
        req=urllib.request.Request(s.opt('MODEL_URL'),raw,headers)
        with urllib.request.urlopen(req,timeout=30) as r:
            return json.load(r)['choices'][0]['message']
    out={'json':False,'tools':False}
    try:
        row=test(dict(messages=[dict(role='user',content='Return JSON {"ok":true}')],response_format={'type':'json_object'}))
        out['json']=json.loads(row['content'])=={'ok':True}
    except Exception:
        pass
    try:
        fn=dict(name='probe',description='Return test value',parameters=dict(type='object',properties={'num':{'type':'integer'}},required=['num']))
        row=test(dict(messages=[dict(role='user',content='Call probe with num=7.')],tools=[dict(type='function',function=fn)]))
        call=row['tool_calls'][0]['function']
        out['tools']=call['name']=='probe' and json.loads(call['arguments'])=={'num':7}
    except Exception:
        pass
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

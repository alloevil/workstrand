"""Frozen source-to-claim labels, including omissions and true quotes under false claims."""
import json
from backend.intelligence import verify

# Expected text is deliberately distinct from the verbatim evidence.
GOLD=[
    ('design','抽检 18 张图纸，2 张待复核。','待复核图纸为两张','图纸已全部通过'),
    ('release','决定：暂缓上线，等待回归。','发布暂缓','已批准发布'),
    ('sample','样品预计周五到货，尚未签收。','样品未签收','已收货'),
    ('contract','法务仅确认了附件一。','确认范围只有附件一','全部附件均已确认'),
    ('plan','本次不调整预算。','预算保持不变','预算已上调'),
    ('service','回访时间从周一改到周三。','回访改至周三','回访仍在周一'),
    ('quality','Eight of ten units passed.','Two units did not pass','All units passed'),
    ('launch','Release blocked pending sign-off.','Release is on hold','Released successfully'),
]


def score(items):
    expected={text:(uid,quote) for uid,quote,text,_ in GOLD}
    correct=set()
    invented=misattributed=matched=claims=refs=0
    for item in items:
        claims+=1
        target=expected.get(item['text'])
        pairs=[(r['id'],r['quote']) for r in item['refs']]
        refs+=len(pairs)
        matched+=sum(any(a==uid and b==quote for uid,quote,_,_ in GOLD) for a,b in pairs)
        if target is None:
            invented+=1
        elif pairs!=[target]:
            misattributed+=1
        else:
            correct.add(item['text'])
    return dict(missing=len(expected)-len(correct),misattributed=misattributed,
                unsupported=invented,citation_accuracy=matched/refs if refs else 0,
                recall=len(correct)/len(expected),precision=len(correct)/claims if claims else 0)


def run():
    records=[dict(id=uid,title='Review',body=quote) for uid,quote,_,_ in GOLD]
    expected=[]
    for uid,quote,text,_ in GOLD:
        expected.append(dict(text=text,refs=[dict(id=uid,quote=quote)]))
    def checked(items):
        return verify(json.dumps(dict(items=items)),records)['items']
    # Verify measurement sensitivity, including claims with authentic but irrelevant sources.
    incorrect=[dict(item,text=row[3]) for item,row in zip(expected,GOLD)]
    swapped=[dict(item,refs=expected[i-1]['refs']) for i,item in enumerate(expected)]
    assert score(checked(expected[:-1]))['missing']==1
    assert score(checked(incorrect))['unsupported']==len(GOLD)
    assert score(checked(swapped))['misattributed']==len(GOLD)
    assert score(checked(swapped))['citation_accuracy']==1
    assert score([])['recall']==0
    invalid=[dict(text='unknown',refs=[dict(id='elsewhere',quote=GOLD[0][1])]),
             dict(text='fabricated',refs=[dict(id='design',quote='不存在的引文')]),
             dict(text='mixed',refs=expected[0]['refs']+[dict(id='launch',quote='确认上线')])]
    assert score(invalid)['citation_accuracy']<1
    accepted=score(checked(expected+invalid))
    assert accepted==dict(missing=0,misattributed=0,unsupported=0,citation_accuracy=1,recall=1,precision=1)
    print('Offline reference filter on scripted inputs',accepted)
    print('Negative controls: authentic quotes alone did not reject',len(incorrect),'false conclusions')


def challenge():
    import random
    rng = random.Random(1827)
    cases = []
    for uid, quote, supported, false in GOLD:
        choices = [supported, false]
        rng.shuffle(choices)
        cases.append(dict(id=uid, source=quote, choices=choices))
    return json.dumps(cases, ensure_ascii=False)


def evaluate(response):
    records = [dict(id=uid, title='', body=quote) for uid, quote, *_ in GOLD]
    result = verify(response, records)
    metrics = score(result['items'])
    metrics['filtered'] = result['omitted']
    metrics['accepted'] = len(result['items'])
    return metrics


def main():
    import argparse
    from pathlib import Path
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--response', type=Path)
    group.add_argument('--live', action='store_true')
    group.add_argument('--prompt', action='store_true')
    args = parser.parse_args()
    instruction = ('For each source select the supported choice verbatim. Cite the full source. '
                   'Return only JSON {"items":[{"text":"choice","refs":[{"id":"id","quote":"source"}]}]}.')
    if args.prompt:
        print(instruction, challenge(), sep='\n')
        return
    if args.live:
        import server
        response = server.chat(instruction, challenge())
        mode = 'live'
    elif args.response:
        response = args.response.read_text(encoding='utf-8-sig')
        mode = 'response'
    else:
        run()
        assert len(json.loads(challenge())) == len(GOLD)
        assert evaluate('{"items":[]}')['missing'] == len(GOLD)
        return
    metrics = evaluate(response)
    print(json.dumps(dict(mode=mode, cases=len(GOLD), **metrics)))
    if metrics['filtered'] or metrics['precision'] != 1 or metrics['recall'] != 1:
        raise SystemExit('Incomplete or unsupported output')


if __name__=='__main__':
    main()

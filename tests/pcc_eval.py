"""Synthetic delivery flows through the production Hermes draft path, journal replay and real agent path."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing
import json
import sqlite3
from types import SimpleNamespace

from backend import claims, entry, intelligence, memory_engine as mem


# First event, second event, third event and final status are independent gold labels.
CASES = [
    ('接口清单', '青屿科技承诺周五提供接口清单。', '已收到青屿科技的接口清单。', '已验收通过青屿科技的接口清单。',
     'promised received accepted', 'accepted'),
    ('装配图纸', '海桐公司说周三前会把装配图纸发我。', '装配图纸收到了，海桐公司今天发的。', '已退回海桐公司的装配图纸。',
     'promised received rejected', 'rejected'),
    ('测试样件', '松云厂承诺明天交付测试样件。', '已收到松云厂的测试样件。', '已验收通过蓝岸厂的测试样件。',
     'promised received accepted', 'received'),
    ('验证报告', '等待墨川团队提交验证报告。', '已收到墨川团队的验证报告。', '已验收通过墨川团队的验证报告。',
     'requested received accepted', 'accepted'),
    ('零件清单', '云帆公司答应周四给我零件清单。', '已收到云帆公司的零件清单。', '已验收通过云帆公司的报价清单。',
     'promised received accepted', 'received'),
    ('校准记录', '远帆实验室承诺在周五前提交校准记录。', '远帆实验室发来的校准记录我收到了。', '已退回远帆实验室的校准记录。',
     'promised received rejected', 'rejected'),
    ('试制方案', '林湾团队说周四前会把试制方案交给我。', '林湾团队承诺下周二提供试制方案。', '已收到林湾团队的试制方案。',
     'promised promised received', 'received'),
    ('报价单', '正在等待星谷公司提供报价单。', '已收到星谷公司的报价单。', '已退回星谷公司的报价单。',
     'requested received rejected', 'rejected'),
    ('packing list', 'Kelm promised to send the packing list by Friday.', 'We received the packing list from Kelm.',
     'Accepted the packing list from Kelm.', 'promised received accepted', 'accepted'),
    ('sample kit', 'Waiting for the sample kit from Myra.', 'Got the sample kit from Myra.',
     'Rejected the sample kit from Myra.', 'requested received rejected', 'rejected'),
    ('wiring diagram', 'Vella promised to deliver the wiring diagram by Monday.', 'Received the wiring diagram from Vella.',
     'We have not accepted the wiring diagram from Vella.', 'promised received unspecified', 'received'),
    ('audit sheet', 'Rinn promised to provide the audit sheet by Tuesday.', 'We got the audit sheet from Rinn.',
     'Accepted the audit sheet from Rinn.', 'promised received accepted', 'accepted'),
]


def note(part, step):
    raw = part['raw']
    title, _, body = raw.strip().partition('\n')
    key = 'n'+str(step)
    meta = {k:part[k] for k in ('raw','template','fields','evidence','facts','sources','event')}
    return dict(id=key, p=part['project'], title=title, body=body.strip(), day=f'2025-12-0{step}',
                time='10:00', captureMode='semantic', wiki=False,
                organised=dict(meta, batch=key, index=0, count=1, corrected=False))


def frame(quote, state):
    return dict(frame=dict(op='work', state=state), refs=[dict(id='n1', quote=quote)])


def measure(index, send):
    topic, first, second, third, stages, gold = CASES[index]
    project = f'Pilot-{index+1}'
    lang = 'en' if topic.isascii() else 'zh'
    question = (f'What is the current delivery status of the {topic} from the first entry? Give only its status.'
                if lang=='en' else f'第一条记录中提到的{topic}，目前交付状态如何？只回答这项的状态。')
    trace, rows, errors, predicted = [], [], [], []
    count = getattr(send,'request_count',None)
    start = count() if count else 0

    def chat(instruction, payload):
        # Scripted readers call this shim. Native tool turns go straight to the
        # gateway, so their request count must come from the gateway itself.
        if count is None:
            trace.append(dict(step=step, phase='review' if instruction==intelligence.REVIEW else phase))
        return send(instruction, payload)

    options = dict(MODEL_URL='isolated', MODEL_NAME='fixture')
    s = SimpleNamespace(chat=chat, opt=getattr(send,'opt',options.get),
                        state=lambda c:dict(rows=rows,rev=1), MODE='local')
    phase = 'entry'
    for step, draft in enumerate([first,second,third],1):
        data = dict(version=3,agent=True,draft=draft,projects=[project],selected=project,memory=False)
        before = count() if count else 0
        try:
            parts = entry.suggest(s,data)['items']
            if len(parts)!=1:
                raise ValueError('Unexpected split')
            rows.append(note(parts[0],step))
            event = parts[0]['event']
            predicted.append(event['type']+'.'+event['stage'])
        except (ValueError, TypeError, RuntimeError, OSError) as exc:
            errors.append([step,type(exc).__name__])
            predicted.append('')
            rows.append(dict(id=f'n{step}', p=project, title=draft, body='', day=f'2025-12-0{step}',
                             time='10:00', captureMode='semantic', wiki=False))
        if count:
            trace.append(dict(step=step,phase=phase,requests=count()-before))
    phase, step = 'answer', 4
    before = count() if count else 0
    with closing(sqlite3.connect(':memory:')) as conn:
        mem.setup(conn,rows)
        s.db = lambda: conn
        result = intelligence.agent(s,dict(project=project,q=question,lang=lang,use=True))
    if count:
        trace.append(dict(step=step,phase='answer_and_review',requests=count()-before))
    records = list(mem.projected(rows).values())
    quote = first.rstrip('。.')
    def check(state):
        return claims.render(frame(quote,state),records,lang)
    expected = check(gold)
    wrong = [k for k in ('accepted','received','rejected') if k!=gold and check(k)]
    checked = [i for i in result['items'] if 'proof' in i]
    labels = ['note.unspecified' if k=='unspecified' else 'delivery.'+k for k in stages.split()]
    # A failed question review may preserve a valid proof for partial display.
    # Keep verifying the proof against the gold label, and score only complete answers.
    correct = bool(expected and result['items']==[expected] and not result['fallback']
                   and result['delivery']=='answered' and result.get('coverage')=='reported')
    return dict(case=index+1, gold=gold, predicted=predicted, labels=labels, errors=errors,
                status=records[0].get('workStates',{}).get(quote,{}).get('state'),
                supported=bool(expected), false_admits=wrong, correct=correct,
                checked=len(checked), incorrect_checked=sum(i!=expected for i in checked),
                result=result, calls=trace, requests=count()-start if count else 0,
                scripted_calls=0 if count else len(trace),
                transport_errors=send.transport_errors() if count else [])


def summary(rows):
    return dict(flows=len(rows), requests=sum(r['requests'] for r in rows),
                scripted_calls=sum(r['scripted_calls'] for r in rows),
                transport_errors=sum(len(r['transport_errors']) for r in rows),
                exact_events=sum(a==b for r in rows for a,b in zip(r['predicted'],r['labels'])),
                extraction_errors=sum(len(r['errors']) for r in rows),
                fallbacks=sum(r['result']['fallback'] for r in rows),
                correct_answers=sum(r['correct'] for r in rows),
                checked=sum(r['checked'] for r in rows), incorrect_checked=sum(r['incorrect_checked'] for r in rows),
                returned=sum(len(r['result']['items']) for r in rows),
                true_rejected=sum(not r['supported'] for r in rows),
                false_accepted=sum(len(r['false_admits']) for r in rows))


def run(remote, directory):
    directory.mkdir(exist_ok=False)
    rows = []
    def flow(index):
        # Separate local tokens, counters and errors for concurrent workflows.
        with remote.session(limit=6) as send:
            return measure(index, send)
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(flow,n) for n in range(len(CASES))]
        for future in as_completed(futures):
            row = future.result()
            (directory/f"case-{row['case']:02}.json").write_text(mem.wire(row),'utf-8')
            rows.append(row)
            print(f'{len(rows)}/{len(CASES)} flows, {remote.calls}/{remote.budget} requests',flush=True)
    report = summary(rows)
    (directory/'summary.json').write_text(mem.wire(report),'utf-8')
    return report


def scripted_responder(index):
    _, first, _, _, stages, gold = CASES[index]
    stages = iter(stages.split())
    def respond(instruction, payload):
        data = json.loads(payload)
        if instruction == intelligence.REVIEW:
            claim, = data['claims']
            expected = frame(first.rstrip('。.'),gold)
            supported = claim['proof']['frame']==expected['frame'] and claim['refs']==expected['refs']
            vote = dict(index=claim['index'], verdict='supported' if supported else 'insufficient')
            parts = [dict(part=p, indices=[claim['index']] if supported else []) for p in data['questionParts']]
            return mem.wire(dict(verdicts=[vote], coverage=parts))
        if 'draft' in data:
            stage = next(stages)
            kind = 'note' if stage=='unspecified' else 'delivery'
            return mem.wire(dict(items=[dict(text=data['draft'], event_type=kind, stage=stage, evidence=data['draft'])]))
        return mem.wire(dict(items=[frame(first.rstrip('。.'),gold)]))
    return respond


def scripted(index):
    from unittest.mock import patch
    from tests.review_fixture import reader
    with patch('backend.runtime_agent.run_hermes',reader):
        return measure(index, scripted_responder(index))


if __name__=='__main__':
    print(summary([scripted(i) for i in range(len(CASES))]))

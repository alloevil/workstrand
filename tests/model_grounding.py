"""Offline acceptance fixtures for attributed suggestions. No real model calls."""
import json
from tests.review_fixture import scripted, reader
from backend import runtime_agent
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import server
from workstrand import analyze

CASES=[
 ('机械设计','尺寸复核','图纸归档'),
 ('客户支持','客户回访','问题关闭'),
 ('发布管理','回滚演练','版本发布'),
 ('采购','样品确认','合同签署'),
 ('项目交付','现场验收','尾款支付'),
 ('研发','数据核对','模型部署'),
 ('Operations','Collect receipts','Approve budget'),
 ('Design','Compare layouts','Publish mockup'),
]


@patch.object(runtime_agent, 'run_hermes', reader)
def drafts():
    with TemporaryDirectory() as tmp, patch.object(server,'DATA',Path(tmp)), patch.object(server,'AUTO',False):
        server.setup()
        rev=0
        for project,quote,fake in CASES:
            note=dict(id='a',p=project,title='Review',day='2026-12-14',time='10:00',body=quote)
            rows=[note,dict(note,id='b',p='Other',body='Outside scope '+fake)]
            rev=server.update(dict(rows=rows,rev=rev))['rev']
            request=dict(ids=['a'],mode='topic',rev=rev)
            good=dict(text='Source',refs=[dict(id='a',quote=quote)])
            wrong=dict(text='Unmatched',refs=[dict(id='a',quote=fake)])
            extra=dict(text='Mixed',refs=good['refs']+[dict(id='b',quote=fake)])
            with patch.object(server,'chat',side_effect=scripted(lambda *_:json.dumps(dict(items=[good,wrong,extra])))) as chat:
                result=server.synthesis(request)
                assert result==dict(items=[good],omitted=2,batches=1),result
                assert 'Outside scope' not in chat.call_args.args[1]
                assert server.synthesis(dict(request,rev=rev-1)) is None
                assert chat.call_count==2
            def revise(*args):
                nonlocal rev
                rev=server.update(dict(rows=[dict(note,body='Changed')],rev=rev))['rev']
                return json.dumps(dict(items=[good]))
            with patch.object(server,'chat',side_effect=scripted(revise)) as chat:
                assert server.synthesis(request) is None
                assert chat.call_count==2
        print(len(CASES),'draft scenarios passed, including edits during inference')


def run():
    from tests.evaluate import offline
    from tests import longitudinal
    offline()
    longitudinal.run()
    drafts()
    for project,quote,fake in CASES:
        for proposals in [[quote,fake],[fake],[],[quote,quote]]:
            note=dict(id='one',title='Review',body='Record '+quote+' after review',p=project,
                      day='2026-12-14',time='09:00',knowledge={'todo':proposals})
            other=dict(note,id='two',body=fake,p='Other')
            report=analyze([other,note],project,note['day'])
            tasks=report['tasks']
            assert len(tasks)==int(quote in proposals),(project,proposals,tasks)
            for task in tasks:
                assert task['source']['note']=='one' and task['source']['quote']==quote
                assert task['origin']=='model' and not task['done']
    print('32 synthetic model output checks passed')


if __name__=='__main__':
    run()

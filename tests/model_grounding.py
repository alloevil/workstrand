"""Offline acceptance fixtures for attributed suggestions. No real model calls."""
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


def run():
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

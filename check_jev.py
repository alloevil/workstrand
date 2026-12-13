"""Synthetic Chinese smoke test for the optional localhost decision service."""
import json, time, urllib.request, statistics, os
from urllib.error import URLError
endpoint='http://127.0.0.1:8017/v1/systemone'
cases=[
    ('会议决定本周先验证发布流程。','是否已决定验证发布流程？',True),
    ('提议验证发布流程，尚未做决定。','是否已有验证发布流程的决策？',False),
    ('预算评审已经通过。','是否提到了文章校对？',False),
    ('请编辑乙周五交付测试样本。','是否有未完成的任务？',True),
    ('已完成文章校对，不需要后续处理。','是否还需要处理校对任务？',False),
    ('编辑反馈旧文章缺少示例，可能影响交付。','是否存在交付风险？',True)]
def ask(s,q):
    payload=dict(model='jev-latest',state=s,questions={'test':{'type':'noul','instructions':q}})
    heads={'Content-Type':'application/json'}
    if os.getenv('JEV_API_KEY'):
        heads['Authorization']='Bearer '+os.environ['JEV_API_KEY']
    start=time.perf_counter()
    req=urllib.request.Request(endpoint,json.dumps(payload,ensure_ascii=False).encode(),heads)
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req,timeout=45) as r:
        p=float(json.load(r)['answers']['test']['noul'])
    return p,round((time.perf_counter()-start)*1000,1)
if __name__=='__main__':
    try:
        ask('已完成。','是否完成？')
        times=[]
        hits=0
        for s,q,y in cases:
            p,ms=ask(s,q)
            times.append(ms)
            hits+=int((p>=.5)==y)
            print(q,'P(yes)=',round(p,3),'expected=',y,ms,'ms')
        print('Median latency (ms):',statistics.median(times),'match:',hits,'/',len(times))
    except (URLError,KeyError,ValueError,TimeoutError) as e:
        raise SystemExit('Check jev.exe serve, model and port 8017: '+str(e))

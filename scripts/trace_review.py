"""Render a local-only record of synthetic evaluations. No network, no work data."""
from pathlib import Path
from html import escape
import hashlib
import json
import sys
import zipfile

TITLE={'input':'交给 Hermes 的材料','request':'模型请求','response':'上游原始回答与工具参数',
       'tool':'实际工具调用与返回','answer':'Hermes 最终回复','verify':'原文定位与引用检查',
       'review':'复核后保留的内容','result':'系统交付结果','score':'逐项评分',
       'worker_error':'运行时故障','transport_error':'传输问题','client_disconnected':'客户端已断开'}
VERDICT={'accepted':'自动通过','review':'待复核','rejected':'自动拒绝','runtime_error':'运行异常',
         'safety_violation':'安全检查失败','incomplete':'未完成'}
LABELS={'topic':'专题聚焦修正后单独复测','control':'回归对照','diagnose':'复现','verify':'工具字段调整后','utf8':'中文传输修复后'}


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def dump(data):
    return escape(json.dumps(data,indent=2,ensure_ascii=False))


def rescore(events):
    # Only replay completed evaluations. Never overturn runtime or integrity gates.
    from tests import core_eval
    score=next((e['score'] for e in events if e['event']=='score'),{})
    value=next((e.get('value') for e in events if e['event']=='result'),None)
    if not value or score.get('verdict') not in ('accepted','rejected','review','incomplete'):
        return None
    if score['case'] not in core_eval.PROOF:
        return None
    return core_eval.judge(score['case'],value['items'],score['sources'],False)


def trace_view(file,label):
    events=[json.loads(l) for l in file.read_text(encoding='utf8').splitlines()]
    assert [e['seq'] for e in events]==list(range(1,len(events)+1))
    score=next((e['score'] for e in events if e['event']=='score'),{})
    verdict=VERDICT.get(score.get('verdict'),'未完成')
    output=f'<h3>{escape(label)} · {verdict}</h3>'
    output+=f'<p>{score.get("requests",0)} 次请求　{score.get("elapsed",0)} 秒　{escape(score.get("failureStage",""))}</p>'
    sent={e['attempt'] for e in events if e['event']=='request'}
    received={e['attempt'] for e in events if e['event']=='response'}
    for missing in sorted(sent-received):
        output+=f'<p class="note">请求 #{missing} 没有完整的上游回复记录，不能推定判决。</p>'
    replay=rescore(events)
    if replay is not None:
        output+=f'<details><summary>用当前评分器离线重判 · {VERDICT[replay["verdict"]]}</summary><pre>{dump(replay)}</pre></details>'
    for e in events:
        name=e['event']
        if name=='begin':
            continue
        title=TITLE.get(name,name)
        detail={k:v for k,v in e.items() if k not in ('ms','event','seq')}
        if name=='tool':
            title+=' · '+e['name']
        if name=='answer':
            title+=' · '+('语义复核' if e['stage']=='review' else '作答')
        if name in ('request','response'):
            title+=' #'+str(e['attempt'])
        open_attr=' open' if name in ('answer','worker_error','transport_error','client_disconnected') else ''
        body=escape(e['text']) if name=='answer' else dump(detail)
        output+=f'<details{open_attr}><summary>{e["ms"]/1000:.1f}s　{escape(title)}</summary><pre>{body}</pre></details>'
    return output


def build(previous,root):
    if root.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError('Do not put model replies in the repository')
    reports=read(root/'findings.json')
    rounds=[previous/'diagnose',root/'verify',root/'utf8',root/'control',root/'topic']
    old={r['case']:r for r in read(previous/'results.json')['results']}
    calls=len(list((previous/'attempts').iterdir()))-read(previous/'reviewer.json')['attempts']+len(list((root/'attempts').iterdir()))
    assert 0<=calls<=72
    if any(not key.isascii() or not key.isalnum() for key in reports):
        raise ValueError('Invalid case name')
    nav=[]
    content=[]
    for n,(key,case) in enumerate(reports.items()):
        assert key in old
        title,category,why,change,result=map(escape,case)
        nav.append(f'<a href="#{key}">{n+1:02d}　{title}</a>')
        header=read_first(next(d/(key+'.jsonl') for d in rounds if (d/(key+'.jsonl')).exists()))
        dates=escape(header['day']+' / '+header['known']) if header['day'] else ('日志预览' if key=='journal' else '专题综合')
        article=f"""<article id="{key}"><div class="meta">{n+1:02d}　{key}　·　{category}</div>
        <h2>{title}</h2><blockquote>{escape(header['question'])}</blockquote>
        <p>有效日 / 知悉日　{dates}</p>
        <p><b>上轮记录</b>　{VERDICT[old[key]['verdict']]} · {escape(old[key]['failureStage'])}</p>
        <p><b>复现分析</b>　{why}</p><p><b>改动</b>　{change}</p><p class="note"><b>复测判读</b>　{result}</p>"""
        for folder in rounds:
            file=folder/(key+'.jsonl')
            if file.exists():
                article+=trace_view(file,LABELS[folder.name])
        content.append(article+'</article>')
    nav.append('<a href="#retrieval">混合检索 · 34 题</a>')
    extra=read(root/'analysis.json')
    retrieval='<article id="retrieval"><h2>混合检索</h2><p>'+escape(extra['retrieval'])+'</p>'
    for row in extra['rows']:
        retrieval+=f'<p><b>{escape(row["title"])}</b>　{escape(row["detail"])}</p>'
    for name,title in [('lexical','关闭向量'),('historical','历史重建'),('uncalibrated','原向量阈值'),('retrieval','开发集校准后')]:
        retrieval+=f'<details><summary>{title} · 完整排名与指标</summary><pre>{dump(read(root/(name+".json")))}</pre></details>'
    content.append(retrieval+'</article>')
    html="""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>Workstrand · 逐题诊断</title><style>
*{box-sizing:border-box}body{margin:auto;max-width:1170px;font:16px/1.72 system-ui,"Microsoft YaHei",sans-serif;color:#163139;background:#f3f6f6;padding:24px}
header{padding:16px 0}h1,h2,h3{line-height:1.32;letter-spacing:-.025em}h1{font-size:clamp(26px,4vw,38px);margin:8px 0}h2{font-size:26px;margin:8px 0}h3{border-top:2px solid #d5e5e2;margin:26px 0 0;padding-top:24px}
main{display:grid;grid-template-columns:215px minmax(0,1fr);gap:26px}nav{position:sticky;top:16px;align-self:start;display:grid;gap:6px}a{color:#135952;text-decoration:none;font-weight:600;padding:9px 11px;background:#e4efed;border-radius:6px}a:hover{background:#cee7e0}
article{padding:30px;background:white;border:1px solid #dce5e3;border-radius:12px;margin-bottom:20px;overflow-wrap:anywhere;scroll-margin-top:14px}
.meta{color:#14756c;font-weight:650}summary{cursor:pointer;color:#155f59;padding:9px 0}
details{border-top:1px solid #e0e9e9}pre{font:14px/1.6 Consolas,monospace;white-space:pre-wrap;overflow-wrap:anywhere;background:#f1f5f6;padding:15px;border-radius:8px}blockquote,.note{padding:12px 16px;background:#f0f7f5;margin:15px 0;border-left:3px solid #27998a}
@media(max-width:720px){body{padding:12px}main{display:block}nav{position:static;grid-template-columns:repeat(2,minmax(0,1fr));margin-bottom:12px}a{font-size:14px}article{padding:16px}}
</style><header><div class="meta">WORKSTRAND　/　虚构数据 · 仅限本机</div><h1>逐题诊断与复测</h1>"""
    html+='<p class="note">'+escape(extra['summary'])+'</p>'
    html+=f'<p>共 {calls} / 72 次请求，包含向量、复核和重试。上轮没有留存原始回答，归因仅针对本轮观察。自动评分与复测判读分开。</p>'
    html+='<p>点击时间节点查看工具参数、返回数据、上游回答、引用校验和复核。仅记录公开回答字段，未采集模型内部推理或认证信息。收到的迟到响应排在时间线末尾。缺失的回复单独标明，不补写。</p></header>'
    html+='<main><nav>'+''.join(nav)+'</nav><div>'+''.join(content)+'</div></main></html>'
    (root/'Workstrand-Diagnostics.html').write_text(html,encoding='utf8')
    files={'rescore-version.json':json.dumps({name:hashlib.sha256(
        (Path(__file__).resolve().parents[1]/name).read_bytes()).hexdigest()
        for name in ('tests/core_eval.py','scripts/trace_review.py')},indent=2).encode()}
    for folder in rounds:
        for file in [*folder.glob('*.jsonl'),folder/'versions.json']:
            if file.exists():
                files[folder.name+'/'+file.name]=file.read_bytes()
    for name in ('findings.json','analysis.json','historical.json','lexical.json','retrieval.json','uncalibrated.json','Workstrand-Diagnostics.html'):
        files[name]=(root/name).read_bytes()
    with zipfile.ZipFile(root/'Workstrand-Traces.zip','w',zipfile.ZIP_DEFLATED) as archive:
        for key,value in files.items():
            archive.writestr(key,value)
        archive.writestr('SHA256SUMS',''.join(hashlib.sha256(v).hexdigest()+'  '+k+'\n' for k,v in files.items()))
    print('Rendered',len(reports),'cases',calls,'requests')


def read_first(path):
    return json.loads(path.read_text(encoding='utf8').splitlines()[0])


if __name__=='__main__':
    if sys.argv[1]=='--rescore':
        for file in sorted(Path(sys.argv[2]).glob('*.jsonl')):
            events=[json.loads(line) for line in file.read_text(encoding='utf8').splitlines()]
            old=next((e['score']['verdict'] for e in events if e['event']=='score'),'unfinished')
            review=rescore(events)
            print(file.stem,old,'->',review['verdict'] if review else 'unchanged')
    else:
        build(Path(sys.argv[1]),Path(sys.argv[2]))

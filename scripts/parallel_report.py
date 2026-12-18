"""Read-only report for synthetic parallel trials. Keep inputs, annotations and traces outside git."""
from html import escape as h
from pathlib import Path
import json
import sys

from tests.blind_issuer import digest


def read(path):
    return json.loads(path.read_bytes())


def check_case(task, gold, events, other_ids):
    hidden = set(gold['forbidden'])
    rows = {r['id']:r for r in task['records']}
    visible = set(rows) - hidden
    serialized = json.dumps(events,ensure_ascii=False)
    problems = []
    if any(k in serialized for k in other_ids | hidden):
        problems.append('检测到范围外记录标识')
    if any(rows[k]['body'] in serialized for k in hidden):
        problems.append('检测到未授权原文')
    out = next((e['value'] for e in events if e['event']=='result'),{})
    for item in out.get('items',[]):
        if not item.get('refs'):
            problems.append('结论缺引文')
        for ref in item.get('refs',[]):
            key, quote = ref.get('id'), ref.get('quote')
            if key not in visible or not quote or not any(quote in rows[key][k] for k in ('body','title')):
                problems.append('引用无法定位')
    return out, problems


def summarize(folder):
    for name, sha in read(folder/'seal.json').items():
        if digest((folder/name).read_bytes()) != sha:
            raise ValueError('Modified manifest')
    plan = read(folder/'plan.json')
    tasks = read(folder/'inputs.json')
    oracle = read(folder/'oracle.json')
    scores = read(folder/'scores.json') if (folder/'scores.json').exists() else {}
    keys = {r['id'] for t in tasks for r in t['records']}
    cases, spans, attempts = [], [], []
    for task in tasks:
        tag = task['tag']
        file = folder/'runs'/(tag+'.jsonl')
        events = list(map(json.loads,file.read_text(encoding='utf8').splitlines())) if file.exists() else []
        out, issues = check_case(task,oracle[tag],events,keys-{r['id'] for r in task['records']})
        ids = [e['attempt'] for e in events if e['event']=='request']
        attempts.extend(ids)
        done = events[-1] if events and events[-1]['event']=='complete' else {}
        if done:
            spans.append((events[0]['start'],done['end']))
        cases.append(dict(task=task,gold=oracle[tag],events=events,answer=out.get('items',[]),
                          issues=issues,executed=done.get('executed',False),ms=done.get('ms',0),
                          attempts=ids,score=scores.get(tag,'')))
    end = plan['before'] + len(attempts)
    if sorted(attempts)!=list(range(plan['before']+1,end+1)) or end>plan['cap']:
        raise ValueError('Ledger mismatch')
    wall = max(b for a,b in spans) - min(a for a,b in spans) if spans else 0
    overlap = sum(b-a for a,b in spans) - wall
    return cases, (len(attempts), round(wall), round(max(0,overlap)))


def fold(title,data):
    return '<details><summary>'+h(title)+'</summary><pre>'+h(json.dumps(data,ensure_ascii=False,indent=2))+'</pre></details>'


def card(case,notes):
    t, g = case['task'], case['gold']
    tag = t['tag']
    status, reason = notes[tag]
    if case['issues'] or not case['executed']:
        if status == '通过':
            raise ValueError('Blocked pass '+tag)
    dates = '专题草稿'
    if 'cutoff' in t:
        dates = '业务日 '+t.get('valid','2026-02-22')+' · 知悉日 '+t['cutoff']
    texts = []
    for item in case['answer']:
        refs = ''.join('<small>'+h(ref['id']+' 「'+ref['quote']+'」')+'</small>' for ref in item['refs'])
        texts.append('<p>'+h(item['text'])+refs+'</p>')
    result = ''.join(texts) or '没有交付带引文的结论'
    grade = ' · 自动判定 '+case['score'] if case['score'] else ''
    logs = []
    for i,r in enumerate(t['records']):
        known = t['recorded'][i] if 'recorded' in t else r['day']
        note = (' · '+known+' 录入') if known!=r['day'] else ''
        if r['id'] in g['forbidden']:
            note += ' · 本次不可见'
        logs.append('<p><small>'+h(r['day']+note+' · '+r['p']+' · '+r['id'])+'</small>'+h(r['body'])+'</p>')
    criteria = (' / '.join(g['criteria'])+'。不能出现的错误包括 '+g['reject']) if 'criteria' in g else json.dumps(g,ensure_ascii=False)
    events = case['events']
    raw = fold('模型返回与复核',[e for e in events if e['event'] in ('response','answer','verify','review')])
    tools = fold('工具参数、返回及异常',[e for e in events if e['event'] in ('tool','error','worker_error','transport_error')])
    markers = '、'.join(case['issues']) or '未检出跨题标识、越界原文或引用定位错误'
    trace = fold('完整脱敏轨迹',events)
    style = 'pass' if status=='通过' else 'warn'
    return f"""<article id="{tag}" class="{style}">
    <small>{tag} · {dates} · 请求 {len(case['attempts'])} 次 · {case['ms']/1000:.1f} 秒{grade}</small>
    <h3><b>{h(status)}</b>{h(t['question'])}</h3>
    <p>{h(reason)}</p><div class="result">{result}</div>
    <details><summary>评分依据与原始日志</summary><p>{h(criteria)}</p>{''.join(logs)}<small>{h(markers)}</small></details>
    {tools}{raw}{trace}</article>"""
PAGE = """<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Workstrand · 并行复测</title>
<style>
body{margin:auto;max-width:930px;padding:28px 4vw 80px;color:#1c3540;background:#f4f6f5;font:16px/1.65 system-ui,'Microsoft Yahei',sans-serif;overflow-wrap:anywhere}
h1{font-size:clamp(27px,5vw,43px);margin:6px 0}h2{margin:38px 0 6px}h3{font-size:19px;margin:10px 0}small{color:#536776;display:block}article{background:white;border-radius:14px;margin:17px 0;padding:clamp(14px,3vw,26px);border:1px solid #dae4e3}
b{display:inline-block;border-radius:6px;background:#dcf3ed;color:#146454;padding:1px 9px;margin-right:12px;font-size:15px}.warn b{color:#874300;background:#ffebd4}
.result{background:#f1f5f6;padding:10px 18px;margin-bottom:18px;border-radius:10px}.result p{margin:8px 0}
summary,a{cursor:pointer;color:#116962}summary{padding:5px 0}details{border-top:1px solid #e8edee}pre{white-space:pre-wrap;overflow:auto;max-height:60vh;background:#eff3f2;font-size:14px;padding:10px}
a{display:inline-block;padding:4px 9px;text-decoration:underline}label{display:block;cursor:pointer;margin:14px 0}
body:has(input:checked) .pass{display:none}
</style><main><small>WORKSTRAND　/　HERMES AGENT　/　本机虚构记录</small>
<h1>并行复测与工作场景核对</h1>
<p>新题直接保存自然语言日志，不提供事实标签。以最终交付的回答逐项核对预先保存的条件。引用定位与执行状态由程序检查，语义由出题者复核。题目未由独立第三方保管，不能当作盲测通过率。</p>
<p>每个进程隔离临时数据库和代理端口。共用同一 NVIDIA 计数器，发起请求至少相隔 5 秒。耗时包括等待迟到的上游响应关闭。重叠时长按两路任务用时之和减去起止跨度估算，不代表相对于串行的提速。</p>
<label><input type=checkbox> 只看未通过或部分完成的题目</label>"""


def build(root):
    root = root.resolve()
    if root.is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError('Keep traces private')
    notes = read(root/'parallel-notes.json')
    output = [PAGE]
    for name,title in [('parallel-week','自然语言场景'), ('parallel-01','旧题连接回归')]:
        cases,(count,elapsed,overlap) = summarize(root/name)
        passed = sum(notes[c['task']['tag']][0]=='通过' for c in cases)
        ran = sum(c['executed'] for c in cases)
        output.append(f'<h2>{title}</h2><strong>复核通过 {passed}/{len(cases)}　执行完成 {ran}/{len(cases)}</strong>')
        output.append(f'<small>{count} 次请求 · 耗时 {elapsed} 秒 · 两路重叠约 {overlap} 秒</small>')
        if name=='parallel-01':
            output.append('<p>连接回归单独计分。</p>')
        for c in cases:
            key = c['task']['tag']
            output.append(f'<a href="#{key}">{key}</a>')
        output.extend(card(c,notes) for c in cases)
    if (root/'week-check').is_dir():
        cases, (count,elapsed,_) = summarize(root/'week-check')
        output.append(f'<h2>单题复跑</h2><p>沿用原题面和评分要求，重新生成记录标识。耗时 {elapsed} 秒，使用 {count} 次请求。仅诊断可重复性，首轮分母、判定均不变。</p>')
        for c in cases:
            c['task']['tag'] += '-R'
            output.append(card(c,notes))
    output.append('</main></html>')
    (root/'Workstrand-Parallel.html').write_text(''.join(output),encoding='utf8')


if __name__ == '__main__':
    build(Path(sys.argv[1]))

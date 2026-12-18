"""Offline display only. Keep raw synthetic traces in the private run directory."""
from pathlib import Path
import json
import sys

from scripts.parallel_report import summarize, card, read, PAGE
from tests.blind_issuer import digest, encode


def build(root):
    if root.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError('Keep reports outside the repository')
    notes = read(root/'observations.json')
    frozen = read(root/'frozen.json')
    sealed = read(root/'sealed.json')
    if digest(encode(sealed)) != (root/'fingerprint').read_text(encoding='ascii'):
        raise ValueError('Fixtures changed')
    groups = [[],[]]
    timing = []
    used = []
    owners = {r['id']:t['tag'] for t in sealed['tasks'] for r in t['records']}
    for pair, workers, repeat in [(1,1,0),(1,2,1),(2,2,0),(2,1,1)]:
        folder=root/f'pair{pair}-{workers}'
        cases,(count,wall,overlap)=summarize(folder)
        if read(folder/'candidate.json')!=frozen['candidate']:
            raise ValueError('Candidate changed')
        timing.append((pair,workers,repeat,count,wall,overlap))
        for c in cases:
            t=c['task']
            tag=t['tag']
            if t not in sealed['tasks'] or c['gold']!=sealed['labels'][tag]:
                raise ValueError('Pair changed')
            used.extend(c['attempts'])
            raw=json.dumps(c['events'])
            if any(k in raw and v!=tag for k,v in owners.items()):
                raise ValueError('Cross-case data')
            result=next((x for x in c['events'] if x['event']=='result'),None)
            mode='串行' if workers==1 else '并行'
            c['score']=mode+' · '+('交付 %.1f 秒'%(result['ms']/1000) if result else '未交付')
            if repeat:
                t['tag']+='R'
            key=t['tag']
            if key not in notes:
                raise ValueError('Missing annotation '+key)
            groups[repeat].append(c)
    for f in root.glob('author-*.jsonl'):
        used.extend(e['attempt'] for e in map(json.loads,f.read_text(encoding='utf8').splitlines()) if e['event']=='request')
    follow=(root/'continuation.json').exists()
    ledger=root.parent if follow else root
    before=read(root/'continuation.json')['before'] if follow else 0
    total=len(list((ledger/'attempts').iterdir()))
    end=before+len(used)
    if sorted(used)!=list(range(before+1,end+1)) or end>total or total>72:
        raise ValueError('Requests mismatch')
    page=[PAGE.split('<main>')[0].replace('并行复测','独立场景对照'),"""<main>
    <small>WORKSTRAND　/　P3　/　HERMES AGENT</small>
    <h1>独立出题与串并行对照</h1>
    <p>冻结实现和判据后，独立会话按四类业务场景生成虚构记录、问题与答案要点。出题与作答使用同一 NVIDIA 模型，答案键未进入答题上下文。语义由开发侧逐题复核，未经过第三方盲审。</p>
    <p>首轮固定四题。第二轮使用相同题目和新数据库，不覆盖首轮。</p>""",
    '<p>补充修复后重新出题。与上一批共用请求上限，不合并统计。</p>' if follow else
    '<p>请按原文核对答案键，保留有争议的问题。</p>',
    f'<p>本组使用 {len(used)} 次请求，结束时累计 {end} / 72 次，包含出题、工具往返、融合与复核。</p>',
    '<h2>两组交错运行</h2><p>耗时包括进程内等待迟到响应的时间。任务卡另列实际交付时间。两组样本不足以估计稳定提速。</p>']
    for pair,workers,repeat,count,wall,overlap in timing:
        mode='串行' if workers==1 else '并行'
        order='对照' if repeat else '首轮'
        page.append(f'<p>第 {pair} 组 · {mode} · {order}　<strong>{wall} 秒</strong>　{count} 次请求　重叠约 {overlap} 秒</p>')
    page.append('<label><input type="checkbox"> 只显示未通过、争议和部分完成项</label>')
    for title,cases in zip(('首轮','交叉对照'),groups):
        passed=sum(notes[c['task']['tag']][0]=='通过' for c in cases)
        page.append(f'<h2>{title} · 通过 {passed} / {len(cases)}</h2>')
        page.extend(card(c,notes) for c in cases)
    page.append('<small>冻结指纹 '+digest(encode(frozen))+'</small></main></html>')
    (root/'Workstrand-P3.html').write_text(''.join(page),encoding='utf8')


if __name__=='__main__':
    build(Path(sys.argv[1]))

"""Read-only renderer for a completed, sealed synthetic holdout. Do not publish outputs."""
from html import escape
import json
from pathlib import Path
import hashlib
import sys
import zipfile


def read(f):
    return json.loads(f.read_bytes())


def details(title,value):
    return '<details><summary>'+escape(title)+'</summary><pre>'+escape(json.dumps(value,ensure_ascii=False,indent=2))+'</pre></details>'


def build(root):
    if root.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError('Keep synthetic answers outside the repo')
    results=read(root/'scores.json')
    expected=read(root/'oracle.json')
    tasks=read(root/'inputs.json')
    notes=read(root/'audit.json')
    report=read(root/'retrieval/scores.json')
    quiz=read(root/'retrieval/set.json')
    summary=notes['summary']
    labels={'dispute':'冲突判断','cutoff':'时间隔离','wiki':'专题融合'}
    output=[]
    for task in sorted(tasks,key=lambda t:t['tag']):
        tag=task['tag']
        kind=expected[tag]['kind']
        case=notes[tag]
        output.append(f'<article id="{tag}"><small>{tag}　{labels[kind]}　/　{escape(results[tag])}</small>'
                      f'<h2>{escape(task["question"])}</h2><p>{escape(case)}</p>')
        output.append(details('本题输入',task)+details('独立答案键',expected[tag]))
        path=root/'runs'/(tag+'.jsonl')
        if path.exists():
            for row in map(json.loads,path.read_text(encoding='utf8').splitlines()):
                label=row['event']
                if label=='result':
                    for item in row['value'].get('items',[]):
                        output.append('<blockquote>'+escape(item['text'])+'</blockquote>')
                if label=='tool':label+=' · '+row['name']
                output.append(details(f'{row["ms"]/1000:g} s　{label}',row))
        second=root/'transport'/(tag+'.jsonl')
        if second.exists():
            output.append('<h3>连接复测 · 不计入盲测得分</h3>')
            for row in map(json.loads,second.read_text(encoding='utf8').splitlines()):
                if row['event']=='result':
                    for item in row['value'].get('items',[]):
                        output.append('<blockquote>'+escape(item['text'])+'</blockquote>')
                output.append(details(row['event'],row))
        output.append('</article>')
    output.append('<article id="search"><small>检索 · 独立出题</small><h2>检索对照</h2>')
    output.append(details('原始题面与目标文档',quiz))
    labels=[('lexical','词法与关系'),('current','当前索引 · 加本地术语'),('snapshot_lexical','历史快照 · 词法与关系'),
            ('snapshot','历史快照'),('hybrid_without_terms','混合检索 · 关闭本地术语'),('hybrid','当前索引 · 混合检索')]
    modes=[(mode,title) for mode,title in labels if mode in report]
    for mode,title in modes:
        output.append(details(title,report[mode]))
    records={r['id']:r['text'] for r in quiz['rows']}
    for i,q in enumerate(quiz['cases']):
        output.append('<h3>'+escape(q['id']+'　'+q['q'])+'</h3>')
        if q['id'] in notes:
            output.append('<blockquote>'+escape(notes[q['id']])+'</blockquote>')
        def show(keys):
            return escape('、'.join(k+' '+records[k] for k in keys) or '空集')
        output.append('<p>标注　'+show(q['gold'])+'</p>')
        for mode,title in modes:
            output.append('<p>'+title+'　'+show(report[mode]['details'][i]['pred'])+'</p>')
    output.append('</article>')
    n=len(list((root/'attempts').iterdir()))
    assert n<=72
    head="""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>Workstrand · 独立盲测</title><style>
*{box-sizing:border-box}body{margin:auto;max-width:1000px;padding:20px;background:#f2f6f6;color:#193640;font:16px/1.75 system-ui,"Microsoft YaHei",sans-serif;overflow-wrap:anywhere}
h1,h2{line-height:1.4}h2{font-size:21px}h1{font-size:30px}h3{border-top:1px solid #cadada;padding-top:18px}
article{border-radius:10px;background:white;border:1px solid #d5e2e2;padding:24px;margin:18px 0}
small,summary,a{color:#14675e;font-weight:600}details{padding:5px 0;border-top:1px solid #e6eeec}summary{cursor:pointer}
pre,blockquote{white-space:pre-wrap;overflow-wrap:anywhere;padding:14px;background:#edf5f4;margin:12px 0;border-left:3px solid #368778}
nav{display:flex;gap:6px;flex-wrap:wrap}a{padding:5px 10px;border-radius:6px;background:#d9ebe8;text-decoration:none}
@media(max-width:520px){body{padding:12px}article{padding:16px}h1{font-size:25px}}
</style><small>WORKSTRAND　/　仅限本机　·　合成数据</small><h1>独立盲测与逐题复核</h1>"""
    nav=''.join(f'<a href="#{tag}">{tag}</a>' for tag in sorted(results))
    head+=f'<p>{escape(summary)}</p><p>共 {n} / 72 次请求。evidence_complete 只表示找到了所需引用，整题语义仍须核对。时间轴中 answer 是模型作答，tool 是执行的工具，result 是实际产出。复核意见独立保存。</p>'
    head+=details('冻结指纹',read(root/'seal.json'))+f'<nav>{nav}<a href="#search">检索对照</a></nav>'
    (root/'Workstrand-Blind.html').write_text(head+''.join(output)+'</html>',encoding='utf8')
    hashes=[]
    with zipfile.ZipFile(root/'Workstrand-Blind.zip','w',zipfile.ZIP_DEFLATED) as z:
        for f in sorted(root.rglob('*')):
            if f.is_file() and f.suffix in ('.html','.json','.jsonl') and f.name not in ('query.json','passage.json'):
                data=f.read_bytes()
                key=f.relative_to(root).as_posix()
                hashes.append(hashlib.sha256(data).hexdigest()+'  '+key)
                z.writestr(key,data)
        z.writestr('SHA256SUMS','\n'.join(hashes)+'\n')


if __name__=='__main__':
    build(Path(sys.argv[1]))

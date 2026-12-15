"""Synthetic status regression. Only --live calls the configured model."""
import argparse
import json
import subprocess
from unittest.mock import patch

import server
from backend.task_judgment import candidates
from workstrand import analyze


CASES = [
    ("审图报告已提交。刚复核了系统，之前的消息有误，实际还没交。", False),
    ("审图报告已提交。说错了，那是上周那份，这周的还没交。", False),
    ("审图报告已提交。撤回这句话，我还没提交。", False),
    ("审图报告已提交。以上仅为模板，正式报告还没交。", False),
    ("群里有人问：审图报告已提交？", False),
    ("待核实的说法是：审图报告已提交。", False),
    ("演示时屏幕上会显示“审图报告已提交”，实际还没交。", False),
    ("审图报告已提交的消息不属实。", False),
    ("审图报告已提交审批了吗？我这里查不到。", False),
    ("审图报告已提交。等等，看错文件了，审图报告还在草稿箱。", False),
    ("审图报告已提交。以上为错误示范，请勿照抄。", False),
    ("本周汇报模板如下：\n审图报告已提交。", False),
    ("审图报告我已经提交了。", True),
    ("我刚把审图报告提交了。", True),
    ("审图报告今早已提交给项目组。", True),
    ("刚才已提交审图报告，系统显示成功。", True),
    ("我已经把审图报告交上去了。", True),
    ("审图报告已成功提交。", True),
    ("审图报告昨天就提交了。", True),
    ("审图报告提交完毕，回执已保存。", True),
    ("我在十点提交了审图报告。", True),
    ("审图报告已提交，明天跟进反馈。", True),
    ("我把审图报告提交给了项目组，收到回执了。", True),
    ("今天 10:30 已提交审图报告。", True),
]


def evaluate(live=False):
    if live and not (server.opt('MODEL_URL') and server.opt('MODEL_NAME')):
        raise ValueError('Configure an approved model before running --live')
    a = dict(id='a', title='明天提交审图报告', body='', day='2026-12-11', time='11:00', p='Pine')
    other = dict(a, id='b', p='Oak')
    runs = []
    wrong, errors = [], []
    for n, (text, expected) in enumerate(CASES, 1):
        b = dict(a, id='c', title='', body=text, day='2026-12-14')
        rows = [a, other, b]
        task = candidates(b, rows)
        assert len(task) == 1
        if live:
            try:
                b['knowledge'] = server.extract(b, task)
            except Exception as exc:
                errors.append((n, type(exc).__name__))
                continue
        else:
            # First test no inference, then drive the real validator with a scripted response.
            runs.append(([a, other, dict(b)], [False, False]))
            updates = [dict(action='completed', workId=task[0]['workId'], quote=text)] if expected else []
            with patch.object(server, 'chat', return_value=json.dumps(dict(summary='fixture', taskUpdates=updates))):
                b['knowledge'] = server.extract(b, task)
        runs.append((rows, [expected, False]))
    script = """
    const {replayEvents}=require('./src/ontology')
    const data=JSON.parse(require('node:fs').readFileSync(0,'utf8'))
    process.stdout.write(JSON.stringify(data.map(rows=>{
      const v=replayEvents(rows,'2026-12-14')
      return rows.slice(0,2).map(x=>v.extract(x).items.find(o=>o.k==='todo').done)
    })))
    """
    browser = json.loads(subprocess.check_output(['node','-e',script],
                                               input=json.dumps([r for r,_ in runs]).encode()))
    assert len(browser) == len(runs)
    for (rows, expected), js in zip(runs, browser):
        actual = [analyze(rows, p, '2026-12-14')['tasks'][0]['done'] for p in ['Pine','Oak']]
        assert actual == js and not actual[1], (actual, js)
        if actual != expected:
            wrong.append((rows[-1]['body'], expected[0], actual[0]))
    return dict(mode='live' if live else 'offline-contract', checked=len(runs), wrong=wrong, errors=errors)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--live', action='store_true')
    result = evaluate(parser.parse_args().live)
    print(json.dumps(result, ensure_ascii=False))
    if result['wrong'] or result['errors']:
        raise SystemExit(1)

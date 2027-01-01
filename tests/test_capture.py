import json
from pathlib import Path
import subprocess
import unittest
from backend.capture import evidence
from workstrand import analyze


class CaptureTest(unittest.TestCase):
    def test_future_submissions_remain_tasks(self):
        """A recipient alone does not make a plan a past-tense event."""
        plans = [
            '计划明天把审图报告提交给项目组',
            '请明天把审图报告提交给项目组',
            '希望明天把审图报告提交给项目组',
            '明天把审图报告提交给项目组，后天跟进反馈',
        ]
        rows = [dict(id=str(i), day='2026-12-14', time='10:00', p='Pine', title='', body=text)
                for i, text in enumerate(plans)]
        code = """
        const {extract}=require('./src/ontology')
        const rows=JSON.parse(require('fs').readFileSync(0,'utf8'))
        console.log(JSON.stringify(rows.map(x=>extract(x).items.filter(i=>i.k==='todo'&&!i.done).map(i=>i.v))))
        """
        web = subprocess.check_output(['node', '-e', code], cwd=Path(__file__).resolve().parents[1],
                                      input=json.dumps(rows).encode())
        expected = [[text] for text in plans[:3]] + [['明天把审图报告提交给项目组', '后天跟进反馈']]
        self.assertEqual(json.loads(web), expected)
        for row, quotes in zip(rows, expected):
            tasks = analyze([row], row['p'], row['day'])['tasks']
            self.assertCountEqual([t['source']['quote'] for t in tasks if not t['done']], quotes)

    def test_submission_context(self):
        """A later note may update only the uniquely identified, same-project task."""
        pending = [
            '这条消息没有经过核实。审图报告已提交。',
            '群里传来一句话：审图报告已提交。',
            '下面是草拟的周报。审图报告已提交。',
            '审图报告已提交。上句为测试文本，请勿当真。',
            '审图报告已提交。更正：实际并没有提交。',
            '审图报告已提交？客户在追问。',
            '有人称审图报告已提交，尚未确认。',
            '会后还要核查：审图报告已提交了吗？',
            '审图报告已提交吗？',
            '审图报告已提交，待核实。',
            '测试文案如下：\n审图报告已提交。',
            '以下为假设场景：\n审图报告已取消。',
            '未核实的信息\n审图报告已提交。',
            '据说，审图报告已提交。',
            '审图报告尚未提交。',
            '如果审图报告已提交，明天就可以开会。',
            '审图报告还没交。等确认后再说。',
            '请在周报里写：审图报告已提交。',
            '客户说法存疑。\n审图报告已提交。\n请勿据此销项。',
            '以下是错误案例：\n审图报告已提交。\n实际并未提交。',
            '我已提交审图报告吗？',
            '我已把审图报告提交给项目组了吗',
            '我已把审图报告提交给哪个组',
            '我已把审图报告提交给甲组还是乙组',
            '#Pine 测试文案如下：\n审图报告已提交。',
            '听说我已经提交了审图报告。',
            '审图报告已于今天上午提交，待核实。',
            '如果我已把审图报告提交给项目组，就通知我。',
            '我刚刚提交了审图报告，还没收到回执。',
            '我已把审图报告提交给项目组。尚未核实。',
            '测试文案如下：我已提交审图报告。',
            '审图报告已提交。纠正：其实还没有提交。',
            '审图报告已提交。更正：审图报告尚未提交。',
            '下面是周报草稿。审图报告已提交。',
            '我已经提交了审图报告的附件。',
            '我已提交审图报告，已收到回执但仍有争议。',
        ]
        completed = [
            '审图报告已提交。',
            '我已提交审图报告。',
            '审图报告提前提交了。',
            '审图报告已完成。',
            '审图报告已经提交了。',
            '已提交审图报告。',
            '审图报告已于今天上午提交。',
            '今天上午我已经提交了审图报告。',
            '我已把审图报告提交给项目组。',
            '我刚刚提交了审图报告，已收到回执。',
            '我们已经提交了审图报告。',
            '审图报告已于昨天下午提交。',
            '我已把审图报告提交给评审委员会。',
            '我刚才提交了审图报告。',
            '我们刚提交了审图报告，已收到回执。',
            '测试文案已定稿。审图报告已提交。',
        ]

        def note(uid, day, text, project='Pine'):
            return dict(taskMode='legacy', id=uid, day=f'2026-12-{day:02}', time='11:00',
                        title='', body=text, p=project)

        first = note('first', 11, '明天提交审图报告')
        other = note('other', 13, first['body'], 'Oak')
        cases = []
        for index, text in enumerate(pending + completed):
            update = note('event', 14, text)
            cases.append(([update, other, first], index >= len(pending)))
        # No implicit choice between two open occurrences or an unrelated parent.
        for text in completed:
            update = note('event', 14, text)
            cases.append(([update, other, first, note('repeat', 12, first['body'])], False))
            cases.append(([dict(update, parent='missing'), other, first], False))
        code = """
        const {replayEvents}=require('./src/ontology')
        const input=JSON.parse(require('fs').readFileSync(0,'utf8'))
        const results=input.map(rows=>{
          const view=replayEvents(rows,'2026-12-14')
          return rows.filter(x=>x.id!=='event').map(x=>{
            const item=view.extract(x).items.find(i=>i.k==='todo')
            return [x.id,item.done,item.state]
          }).sort()
        })
        process.stdout.write(JSON.stringify(results))
        """
        output = subprocess.check_output(['node', '-e', code], cwd=Path(__file__).resolve().parents[1],
                                         input=json.dumps([rows for rows, _ in cases]).encode())
        results = json.loads(output)
        self.assertEqual(len(results), len(cases))
        for (rows, done), web in zip(cases, results):
            with self.subTest(update=rows[0], count=len(rows)):
                want = sorted([x['id'], done and x is first, 'completed' if done and x is first else None]
                              for x in rows[1:])
                tasks = [task for project in ('Pine', 'Oak')
                         for task in analyze(rows, project, '2026-12-14')['tasks']
                         if task['source']['note'] != 'event']
                actual = sorted([t['source']['note'], t['done'], t.get('state')] for t in tasks)
                self.assertEqual(actual, want)
                self.assertEqual(web, want)

    def test_web_parity(self):
        fixture = Path(__file__).resolve().parents[1] / 'examples/work-month.json'
        rows = [dict(title='', body=e['text']) for e in json.loads(fixture.read_text('utf-8'))['entries']]
        ai = dict(title='', body='Ship blue then call Pat', knowledge=dict(
            decision=['Ship blue'], todo=['call Pat', 'fiction']))
        rows.extend([ai, dict(ai, corrections=[dict(text='call Pat', kind='')]),
                     dict(ai, knowledge=None, closed=['call Pat']),
                     dict(ai, knowledge=dict(todo=['Ship blue'], decision=['Ship blue then']))])
        code = """
        const {extract}=require('./src/ontology')
        const rows=JSON.parse(require('fs').readFileSync(0,'utf8'))
        console.log(JSON.stringify(rows.map(x=>extract(x).items.map(i=>[i.v,i.k,i.origin]))))
        """
        web = subprocess.check_output(['node', '-e', code], input=json.dumps(rows).encode(), cwd=fixture.parents[1])
        self.assertEqual(json.loads(web), [[list(v) for v in dict.fromkeys(evidence(x)) if v[1]] for x in rows])

    def test_event_parity(self):
        cases = [
            ['SampleCo said they will send the review report by Friday.', 'The review report was moved to Tuesday.'],
            ['别名：小示 = 示例科技','示例科技说周五前会把复核报告发我。','复核报告收到了，小示今天发的。'],
            ['示例科技说周五前会把复核报告发我。','他们改到下周二了'],
            ['示例科技说周五前会把复核报告发我。','示例科技说要推迟到下周二才能给复核报告。'],
            ['Alias: SC = SampleCo', 'SampleCo said they will send the report by Friday.', 'Got the report from SC.'],
            ['设计部那边还在等图纸，所以尺寸验证先放一放。','图纸已补齐'],
            ['等示例科技回一下复核报告。','已收到示例科技的复核报告。'],
            ['尺寸验证因标注样本不足暂停','标注样本已补齐','更正，标注样本仍不足'],
            ['明天提交审图报告','审图报告已开始推进'],
            ['示例科技承诺周五提供复核报告','示例科技承诺下周二提供复核报告','已收到示例科技的复核报告','已退回示例科技的复核报告'],
            ['示例科技承诺周五提供复核报告','复核报告延期至下周二','已收到示例科技的复核报告','更正，收到的是旧版，复核报告还没收到'],
            ['示例科技承诺周五提供复核报告','示例科技的复核报告改到下周二','已收到示例科技的复核报告。后来发现是旧版。'],
            ['Acme promised to send plans by Friday.', 'Received plans from Acme.', 'Accepted plans from Acme.'],
            ['示例科技承诺周五提供复核报告。','已催办示例科技的复核报告。','已收到示例科技的复核报告。'],
            ['等待样本组反馈抽检结果。','已收到样本组的抽检结果。'],
            ['智能审图验证因图纸样本不足暂停。','图纸样本已补齐。','智能审图验证已恢复推进。'],
            ['Acme promised to send the checklist by Friday.', 'Followed up with Acme about the checklist.', 'Received the checklist from Acme.'],
            ['Dimension validation is blocked by missing annotation samples.', 'Annotation samples are ready.', 'Dimension validation resumed.'],
            ['明天提交审图报告。','我把审图报告提交了。','更正，审图报告尚未提交。'],
            ['明天提交审图报告。','审图报告昨天就交了。','审图报告被退回，需要重新提交。'],
            ['明天提交审图报告。','同事猜测。审图报告已提交。','审图报告已经交上去了。'],
            ['We will submit the report tomorrow.', 'The report was submitted.', 'Correction: The report was not submitted.'],
            ['明天提交报告。', '同事猜测，报告已提交。', '报告已取消。报告重新开启。'],
            ['明天提交报告。', '尚需确认，报告已提交。', '报告已提交。报告改到周五。'],
            ['We will submit the checklist tomorrow.', 'The checklist was moved to Friday.', 'The checklist was submitted.'],
            ['明天提交报告。','听说，报告已完成。','报告已完成。','明天提交报告。','报告已完成。'],
            ['明天提交报告。','报告已完成。','报告重新开启。','报告已完成。'],
            ['明天提交报告。','报告已完成。','报告重新开启。','报告延期至周五。'],
            ['We will submit the report tomorrow.', 'Reportedly, the report was submitted.'],
            ['#Pilot 明天提交审图报告。风险：样本不足。', '审图报告改为下周三提交。',
             '样本不足的问题已解决。审图报告已提交。', '审图报告重新开启。', '审图报告已取消。'],
            ['We will submit the report tomorrow. Risk: Shortage.', 'The report was moved to Friday.',
             'Shortage resolved. The report was submitted.', 'The report was reopened.'],
            ['明天提交智能审图方案。', '由于样本不足，方案延期至周五。', '样本已经补齐，方案提前提交了。'],
            ['明天提交报告。明天复核报告。', '报告已完成。', '报告已复核。'],
            ['如果评审通过，明天通知供应商。', '明天提交报告。', '报告改为2026-02-30提交。'],
        ]
        code = """
        const {replayEvents}=require('./src/ontology')
        const rows=JSON.parse(require('fs').readFileSync(0,'utf8'))
        const view=replayEvents(rows,'2026-12-31')
        const src=r=>({note:r.x.id,quote:r.v,day:r.x.day,version:r.version})
        console.log(JSON.stringify(view.events.map(e=>({type:e.type,status:e.status,reason:e.reason,workId:e.workId,source:src(e.source),
            target:e.target&&src(e.target),when:e.when,before:e.before,daysEarly:e.daysEarly}))))
        """
        for notes in cases:
            rows = [dict(taskMode='legacy', id=str(i), day=f'2026-12-{7+i:02}', time='10:00',
                         title='', body=text, p='Pilot') for i, text in enumerate(notes)]
            report = analyze(rows[::-1], 'Pilot', '2026-12-31')
            web = subprocess.check_output(['node', '-e', code], input=json.dumps(rows).encode(),
                                          cwd=Path(__file__).resolve().parents[1])
            self.assertEqual(json.loads(web), report['events'])
            self.assertTrue(report['events'])
        self.assertEqual(report['events'][0]['status'], 'waiting')
        self.assertEqual(report['events'][-1]['status'], 'invalid')

    def test_follow_up_and_resume(self):
        from backend.memory_engine import projected
        from workstrand import agent_context

        def note(i, text):
            return dict(taskMode='legacy', id=str(i), p='Pilot', title=text, body='', time='10:00', day=f'2026-12-{7+i:02}')

        promise = note(0, '示例科技承诺周五提供复核报告')
        paused = note(1, '尺寸验证因标注样本不足暂停')
        supply = note(2, '标注样本已补齐')
        rows = [promise, paused, supply, note(3, '已催办示例科技的复核报告')]
        end = '2026-12-14'
        report = analyze(rows, 'Pilot', end)
        facts = {f['source']['note']: f for f in agent_context(report)['facts'] if f['kind'] == 'open'}
        self.assertEqual(facts['0']['when'], '2026-12-11')
        self.assertEqual(facts['0']['flow']['actor'], '示例科技')
        self.assertEqual(facts['0']['followed'], '2026-12-10')
        self.assertEqual(facts['1']['ready']['note'], '2')
        view = projected(rows, today=end)
        self.assertEqual(view['1']['workStates'][paused['title']]['ready']['note'], '2')
        self.assertEqual(view['0']['workStates'][promise['title']]['followed'], '2026-12-10')
        for override in [dict(p='Other'), dict(demo=True), dict(wiki=True), dict(title='听说标注样本已补齐')]:
            task = analyze([paused, dict(supply, **override)], 'Pilot', end)['tasks'][0]
            self.assertNotIn('ready', task)
        rows.extend([note(4, '已收到示例科技的复核报告'), note(5, '尺寸验证已恢复推进')])
        view = projected(rows, today=end)
        self.assertNotIn(promise['title'], view['0']['closed'])
        self.assertEqual(view['0']['workStates'][promise['title']]['state'], 'received')
        rows.append(note(6, '已验收通过示例科技的复核报告'))
        view = projected(rows, today=end)
        self.assertIn(promise['title'], view['0']['closed'])
        self.assertEqual(view['1']['workStates'][paused['title']]['state'], 'resumed')
        facts = [f for f in agent_context(analyze(rows, 'Pilot', end))['facts'] if f['kind'] == 'open']
        self.assertEqual(len(facts), 1)
        self.assertEqual(facts[0]['source']['note'], '1')
        self.assertEqual(facts[0]['state'], 'resumed')
        self.assertNotIn('ready', facts[0])
        self.assertNotIn('flow', facts[0])

    def test_condition_activation(self):
        gate = dict(taskMode='legacy', id='g', title='📐 评审', body='如果公差补齐，明天提交验收报告', day='2026-12-07',
                    p='Pilot', time='10:00')
        task = dict(taskMode='legacy', id='t', title='待办：2026-12-09 提交验收报告', body='', day='2026-12-08',
                    p='Pilot', time='10:00', parent='g', activation=dict(version=1, offset=5, length=len(gate['body'])))
        def check(*rows, day='2026-12-08'):
            return analyze(rows, 'Pilot', day)['events'][0]
        self.assertEqual(check(gate, task)['status'], 'activated')
        self.assertEqual(check(gate, task)['target']['note'], 't')
        self.assertEqual(check(gate, task, day=gate['day'])['status'], 'waiting')
        self.assertEqual(check(gate, task, dict(task, id='other'))['status'], 'conflict')
        for change in [dict(versions=[{}]), dict(parent='x'), dict(p='Other'), dict(activation={}),
                       dict(demo=True), dict(wiki=True), dict(activation=dict(version=1, offset=6, length=3))]:
            self.assertEqual(check(gate, dict(task, **change))['status'], 'waiting')
        self.assertEqual(check(dict(gate, versions=[{}]), task)['status'], 'waiting')
        finish = dict(gate, id='f', title='验收报告已提交', body='', day='2026-12-09')
        self.assertTrue(analyze([gate, finish, task], 'Pilot', finish['day'])['tasks'][0]['done'])

    def test_work_history(self):
        from backend.memory_engine import projected
        from workstrand import agent_context
        a = dict(taskMode='legacy', id='a', p='Pilot', title='明天提交报告', body='', day='2026-12-06', time='10:00')
        rows = [a] + [dict(a, id=str(i), day=f'2026-12-0{i}', title=text)
                      for i, text in enumerate(['报告延期至周五', '报告已提交', '更正，报告尚未提交'], 7)]
        report = analyze(rows, 'Pilot', '2026-12-09')
        task = report['tasks'][0]
        self.assertFalse(task['done'])
        self.assertEqual(task['state'], 'corrected')
        self.assertEqual(task['when'], '2026-12-11')
        self.assertEqual(agent_context(report)['facts'][0]['workId'], task['workId'])
        state = projected(rows, today='2026-12-09')['a']['workStates'][a['title']]
        self.assertEqual(state['workId'], task['workId'])
        self.assertEqual(state['when'], task['when'])
        check = dict(quote=a['title'], day='2026-12-08', done=True, at='2026-12-08T12:00:00Z')
        manual = [dict(a, checks=[check], closed=[a['title']])]
        self.assertFalse(analyze(manual, 'Pilot', '2026-12-07')['tasks'][0]['done'])
        self.assertEqual(analyze(manual, 'Pilot', '2026-12-08')['events'][0]['type'], 'checked')

    def test_event_context(self):
        from workstrand import agent_context
        rows = [dict(taskMode='legacy', id=str(i), day=f'2026-12-0{7+i}', time='10:00', title='', body=text, p='Pilot')
                for i, text in enumerate(['明天提交审图方案。风险：样本不足。', '审图方案延期至周五。',
                                          '样本已补齐，方案提前提交了。'])]
        report = analyze(rows, 'Pilot', '2026-12-08')
        self.assertEqual(report['tasks'][0]['when'], '2026-12-11')
        self.assertEqual(agent_context(report)['facts'][0]['update']['note'], '1')
        report = analyze(rows, 'Pilot', '2026-12-09')
        self.assertTrue(report['risks'][0]['done'])
        self.assertFalse(report['tasks'][0]['done'])
        rows[2]['eventLinks'] = [dict(text='方案提前提交了', id='0', version=1, offset=1, length=8)]
        report = analyze(rows, 'Pilot', '2026-12-09')
        self.assertTrue(report['tasks'][0]['done'])
        self.assertFalse(agent_context(report)['facts'])
        rows[0]['versions'] = [{}]
        report = analyze(rows, 'Pilot', '2026-12-09')
        self.assertFalse(report['tasks'][0]['done'])
        self.assertEqual(report['events'][-1]['status'], 'stale')


    def test_month_of_deliveries(self):
        """Replay 1,000 synthetic notes. Same names across projects must stay isolated."""
        rows = []
        gold = {}
        for project in range(10):
            for batch in range(10):
                topic = f'清单第{batch}批'
                prefix = f'p{project}-b{batch}-'
                accept = (batch + project) % 2 == 0
                notes = [
                    '别名：小示 = 示例科技',
                    f'示例科技说周五前会把{topic}发我。',
                    f'示例科技承诺下周二提供{topic}',
                    f'已催办小示的{topic}',
                    f'听说，已收到示例科技的{topic}',
                    f'已收到其他公司的{topic}',
                    f'{topic}收到了，小示今天发的。',
                    f'已退回示例科技的{topic}',
                    f'已收到示例科技的{topic}',
                    f'已验收通过示例科技的{topic}' if accept else '等待人工验收',
                ]
                gold[prefix+'1'] = [accept, 'accepted' if accept else 'received']
                for step, body in enumerate(notes):
                    rows.append(dict(taskMode='legacy', id=prefix+str(step), p=f'Project{project}', title='', body=body,
                                     day=f'2026-12-{batch*3+1+step//4:02}', time=f'{8+step:02}:00'))
        web = """
        const {replayEvents}=require('./src/ontology')
        const rows=JSON.parse(require('fs').readFileSync(0,'utf8'))
        const view=replayEvents(rows,'2026-12-30')
        const tasks=rows.flatMap(x=>view.extract(x).items.filter(o=>o.k==='todo').map(o=>[x.id,o.done,o.state]))
        console.log(JSON.stringify(tasks))
        """
        results = json.loads(subprocess.check_output(['node', '-e', web], input=json.dumps(rows[::-1]).encode(),
                                                      cwd=Path(__file__).resolve().parents[1]))
        self.assertEqual(len(results), len(gold))
        self.assertEqual({key: value for key, *value in results}, gold)
        for project in range(10):
            report = analyze(rows[::-1], f'Project{project}', '2026-12-30')
            self.assertEqual(len(report['tasks']), 10)
            for task in report['tasks']:
                self.assertEqual([task['done'], task['state']], gold[task['source']['note']])
            for event in report['events']:
                if event['status'] == 'applied':
                    self.assertEqual(event['source']['note'][:-1], event['target']['note'][:-1])
                    self.assertNotIn(event['source']['note'][-1], '45')

        # The same timeline using grounded v3 suggestions, with NO personal todo facts.
        from backend import claims, memory_engine as mem
        for row in rows:
            step = int(row['id'].split('-')[-1])
            raw = row.pop('body')
            row.pop('taskMode')
            row.update(captureMode='semantic', title=raw, body='')
            stage = {1:'promised',2:'promised',5:'received',6:'received',7:'rejected',
                     8:'received',9:'accepted' if raw.startswith('已验收') else None}.get(step)
            if stage:
                row['organised'] = dict(raw=raw, evidence=raw, facts=[], fields={}, sources=[],
                    event=dict(type='delivery',stage=stage,span=[0,len(raw)],fields=[],facts=[]))
        results = json.loads(subprocess.check_output(['node','-e',web],input=json.dumps(rows[::-1]).encode(),
                                                      cwd=Path(__file__).resolve().parents[1]))
        self.assertEqual(len(results),len(gold))
        self.assertEqual({key:value for key,*value in results},gold)
        records = mem.projected(rows[::-1], today='2026-12-30')
        self.assertEqual(sum(len(r.get('workStates',{})) for r in records.values()),100)
        for key, (_,stage) in gold.items():
            quote = records[key]['title'].rstrip('。')
            for test in ('received','accepted'):
                claim = dict(frame=dict(op='work',state=test),refs=[dict(id=key,quote=quote)])
                self.assertEqual(bool(claims.render(claim,list(records.values()),'zh')),stage==test)
            for step in '2678':
                self.assertEqual(list(records[key[:-1]+step]['eventStates'].values()),['applied'])

    def test_delivery_agent(self):
        from tests import pcc_eval as suite
        rows = [suite.scripted(i) for i in range(len(suite.CASES))]
        report = suite.summary(rows)
        self.assertEqual(report['correct_answers'],12)
        self.assertEqual(report['requests'],0)
        self.assertEqual(report['scripted_calls'],60)
        self.assertEqual(report['fallbacks'],0)
        for row in rows:
            self.assertEqual([call['phase'] for call in row['calls']], ['entry']*3+['answer','review'])
            self.assertEqual(row['result']['coverage'],'reported')
        self.assertEqual(report['false_accepted'],0)
        self.assertEqual(report['true_rejected'],0)
        def bad(*_):
            raise ValueError()
        from tests.review_fixture import reader
        from unittest.mock import patch
        with patch('backend.runtime_agent.run_hermes',reader):
            error = suite.measure(0,bad)
        self.assertEqual(len(error['calls']),4)
        self.assertEqual(len(error['errors']),3)
        self.assertFalse(error['correct'])
        self.assertTrue(error['result']['fallback'])

    def test_delivery_label_and_quote_disagreements(self):
        from backend import grounding, claims, memory_engine as mem
        from tests.pcc_eval import frame, note
        def entry(i, text, label, excerpt=None):
            kind, stage = label.split('.')
            item = dict(event_type=kind,stage=stage,evidence=excerpt or text)
            prepared, event = grounding.prepare(item,text,text,[],'Bay')
            return note(dict(prepared,project='Bay',raw=text,event=event,facts=[],sources=[]),i)
        a = entry(1,'等待墨川团队提交验证报告。','delivery.promised')
        b = entry(2,'已收到墨川团队的验证报告。','delivery.received')
        c = entry(3,'已退回墨川团队的验证报告。','other.recorded')
        self.assertEqual(a['organised']['event']['stage'],'requested')
        self.assertEqual(c['organised']['event']['stage'],'rejected')
        records = list(mem.projected([a,b,c]).values())
        q = a['title']
        self.assertIsNone(claims.render(frame(q,'received'),records,'zh'))
        proof = claims.render(frame(q,'rejected'),records,'zh')
        self.assertTrue(proof and claims.matches(proof,records,'zh'))
        self.assertEqual(proof['refs'][0]['quote'],q[:-1])
        stale = entry(3,'已退回墨川团队的验证报告。','other.recorded','验证报告')
        uncertain = list(mem.projected([a,b,stale]).values())
        self.assertIsNone(claims.render(frame(q,'received'),uncertain,'zh'))
        self.assertIsNone(claims.render(frame(q,'rejected'),uncertain,'zh'))
        fixed = entry(4,'已验收通过墨川团队的验证报告。','delivery.accepted')
        self.assertIsNotNone(claims.render(frame(q,'accepted'),list(mem.projected([a,b,stale,fixed]).values()),'zh'))
        for bad in [q+'。',q[:-1]+'.','验证报告。']:
            self.assertIsNone(claims.render(frame(bad,'rejected'),records,'zh'))
        for item in [entry(3,'已验收通过墨川团队的验证报告。','other.recorded'),
                     entry(3,'已退回墨川团队的验证报告。','other.recorded','验证报告'),
                     entry(3,'假设已退回墨川团队的验证报告。','other.recorded')]:
            self.assertEqual(item['organised']['event']['type'],'other')

    @staticmethod
    def _delivery_history():
        from tests.pcc_eval import note

        def entry(i, text, stage):
            event = dict(type='delivery', stage=stage, span=[0, len(text)])
            return note(dict(raw=text, project='Oak', template='交付', fields={}, evidence=text,
                             facts=[], sources=[], event=event), i)

        return [entry(1, '青屿承诺周五提供接口清单。', 'promised'),
                entry(2, '已收到青屿的接口清单。', 'received'),
                entry(3, '已验收通过青屿的接口清单。', 'accepted'),
                entry(4, '已退回青屿的接口清单。', 'rejected')]

    def test_opposite_delivery_outcome_withholds_current_proof_only(self):
        from backend import claims, memory_engine as mem
        from tests.pcc_eval import frame

        first, receipt, passed, returned = self._delivery_history()
        quote = first['title'][:-1]
        original = [first, receipt, passed]
        rows = [*original, returned]

        def project(notes, day='2025-12-31'):
            return mem.projected(notes, today=day)
        def accepted(records):
            return claims.render(frame(quote, 'accepted'), list(records.values()), 'zh')

        past = project(rows, passed['day'])
        proof = accepted(past)
        self.assertTrue(proof)
        current = project(rows[::-1])
        self.assertIsNone(accepted(current))
        self.assertFalse(claims.matches(proof, list(current.values()), 'zh'))
        self.assertNotIn(quote, current['n1']['closed'])
        self.assertNotIn('workStates', current['n1'])
        self.assertEqual(current['n4']['eventStates'][returned['title'][:-1]], 'conflict')
        self.assertEqual(accepted(project(rows, passed['day'])), proof)
        self.assertEqual(accepted(project(original)), proof)
        for change in [dict(ignoredEvents=[returned['title'][:-1]]), dict(p='Other'),
                       dict(title='误报，未退回。'), dict(parent='not-the-promise')]:
            self.assertEqual(accepted(project([*original, dict(returned, **change)])), proof)
        # A later batch of the very same material has its own delivery history.
        again = [*original, dict(first, id='n4', day='2025-12-04'),
                 dict(receipt, id='n5', day='2025-12-05'),
                 dict(returned, id='n6', day='2025-12-06')]
        separate = project(again)
        self.assertEqual(accepted(separate), proof)
        self.assertEqual(separate['n4']['workStates'][quote]['state'], 'rejected')
        contrary = [first, receipt, dict(returned, day='2025-12-03'), dict(passed, day='2025-12-04')]
        self.assertNotIn('workStates', project(contrary)['n1'])
        redelivered = [*contrary, dict(receipt, id='n5', day='2025-12-05'),
                       dict(passed, id='n6', day='2025-12-06')]
        self.assertTrue(accepted(project(redelivered)))
        code = """
        const {replayEvents}=require('./src/ontology')
        const groups=JSON.parse(require('fs').readFileSync(0,'utf8'))
        console.log(JSON.stringify(groups.map(rows=>{
          const view=replayEvents(rows,'2025-12-31')
          const task=view.extract(rows[0]).items.find(item=>item.k==='todo')
          return [view.events.at(-1).status,Boolean(task.disputed)]
        })))
        """
        web = subprocess.check_output(['node', '-e', code], input=json.dumps([rows, contrary, again, redelivered]).encode(),
                                      cwd=Path(__file__).resolve().parents[1])
        self.assertEqual(json.loads(web), [['conflict', True], ['conflict', True], ['applied', False], ['applied', False]])

    def test_accepted_delivery_never_becomes_a_personal_task(self):
        from backend import task_judgment
        rows = self._delivery_history()[:3]
        item, = analyze(rows, 'Oak', '2025-12-31')['tasks']
        change = dict(workId=item['workId'], version=1, action='reopened', quote='需返工')
        stale = dict(id='other', p='Oak', title='需返工', body='', day='2025-12-09',
                     knowledge=dict(taskUpdates=[change]))
        self.assertEqual(task_judgment.personal_tasks(rows), [])
        current, = analyze([*rows, stale], 'Oak', '2025-12-31')['tasks']
        self.assertEqual(current['state'], 'accepted')
        self.assertTrue(current['done'])
        code = """
        const {replayEvents}=require('./src/ontology')
        const rows=JSON.parse(require('fs').readFileSync(0,'utf8'))
        const item=replayEvents(rows,'2025-12-31').extract(rows[0]).items.find(o=>o.k==='todo')
        console.log(JSON.stringify([item.state,item.done]))
        """
        web = subprocess.check_output(['node', '-e', code], input=json.dumps([*rows, stale]).encode(),
                                      cwd=Path(__file__).resolve().parents[1])
        self.assertEqual(json.loads(web), ['accepted', True])

    def test_semantic_delivery_boundaries(self):
        from backend import claims, memory_engine as mem
        from tests.pcc_eval import frame, note
        def record(i,raw,stage):
            return note(dict(raw=raw,project='Oak',template='交付',fields={},evidence=raw,facts=[],sources=[],
                       event=dict(type='delivery',stage=stage,span=[0,len(raw.encode('utf-16-le'))//2])),i)
        first = record(1,'青屿🚚承诺周五提供接口清单。','promised')
        received = record(2,'已收到青屿🚚的接口清单。','received')
        accepted = record(3,'已验收通过青屿🚚的接口清单。','accepted')
        q = first['title'][:-1]
        def project(*rows):
            return list(mem.projected(rows,today='2025-12-31').values())
        claim = frame(q,'accepted')
        checked = claims.render(claim,project(first,received,accepted),'zh')
        self.assertTrue(checked)
        meta = received['organised']
        for bad in [dict(received,p='Pine'),dict(received,wiki=True),dict(received,title='实际未收到'),
                    dict(received,ignoredEvents=[received['title'][:-1]]),
                    dict(received,corrections=[dict(text=received['title'],kind='')]),
                    dict(received,organised=dict(meta,evidence='已签收')),
                    dict(received,organised=dict(meta,event=dict(meta['event'],stage='accepted'))),
                    dict(received,organised=dict(meta,event=dict(meta['event'],span=[0,500]))),
                    dict(received,organised=dict(meta,event=dict(meta['event'],span=[False,12]))),
                    record(2,'听说，已收到青屿🚚的接口清单。','received'),
                    record(2,'如果已收到青屿🚚的接口清单。','received'),
                    record(2,'已收到青屿🚚的接口清单。上句仅为示例。','received')]:
            records = project(first,bad,accepted)
            self.assertFalse(claims.matches(checked,records,'zh'))
            self.assertIsNone(claims.render(claim,records,'zh'))
        self.assertIsNone(claims.render(claim,project(first,accepted),'zh'))
        self.assertIsNone(claims.render(claim,project(first,dict(first,id='duplicate'),received,accepted),'zh'))
        self.assertIsNone(claims.render(claim,project(dict(first,closed=[q]),received,accepted),'zh'))
        self.assertIsNone(claims.render(claim,project(first,received,accepted,
            dict(record(3,'已退回青屿🚚的接口清单。','rejected'),id='reject')),'zh'))
        self.assertFalse(list(evidence(record(1,'青屿未承诺周五提供接口清单。','promised'))))
        self.assertFalse(list(evidence(record(1,'青屿承诺周五提供接口清单。','requested'))))

    def test_report(self):
        case = dict(id='e', p='Pilot', day='2026-12-01', time='10:00', title='Review',
                    body='暂时放弃工艺生成，优先推进智能审图，下周约示例科技交流。')
        report = analyze([case], 'Pilot', case['day'])
        self.assertEqual([d['state'] for d in report['decisions']], ['pending', 'pending'])
        self.assertEqual(report['tasks'][0]['source']['quote'], '下周约示例科技交流')
        model = dict(case, body='Ship blue then call Pat', knowledge={
            'decision': ['Ship blue'], 'todo': ['call Pat', 'fiction']})
        report = analyze([model], 'Pilot', case['day'])
        self.assertEqual(report['tasks'][0]['origin'], 'model')
        self.assertEqual(report['decisions'][0]['state'], 'pending')
        self.assertEqual(len(report['tasks']), 1)


if __name__ == '__main__':
    unittest.main()

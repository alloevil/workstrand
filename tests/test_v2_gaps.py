"""Synthetic regression cases derived from the review, never from private model replies."""
import json
import unittest
from unittest.mock import patch
import server as s
import workstrand
from backend import facts, intelligence as ai, runtime_agent, fusion, work_memory
from tests import test_refactor as fx, test_delivery as delivery
from tests.test_core import stamp


class Snapshot(unittest.TestCase):
    setUp, state, save = fx.Refactor.setUp, fx.Refactor.state, fx.Refactor.save
    accept, read = fx.Refactor.accept, fx.Refactor.read

    def test_integrity_live(self):
        """D01 Corrupt the ledger only. No active facts may be endorsed."""
        self.accept(self.owner)
        with s.db() as c:
            c.execute("UPDATE journal SET hash='broken' WHERE seq=1")
        for kw in ({},dict(validOn='2026-04-08')):
            with self.subTest(kw=kw), self.assertRaisesRegex(ValueError,'integrity'):
                self.read(**kw)

    def test_integrity_wiki(self):
        """D01 Current editions must use the same journal check as history."""
        self.accept(self.owner)
        with s.db() as c:
            c.execute("UPDATE journal SET hash='broken' WHERE seq=1")
        with self.assertRaisesRegex(ValueError,'integrity'):
            ai.editions(s,'星桥')

    def test_task_continuity(self):
        """R1-04 A handover changes the task version, never its identity or old due text."""
        rows=self.state()['rows']
        rows[0]['body']='星桥任务：周三复测。'
        rows[1]['body']='星桥任务：周三取消，改周五复测。'
        self.save(rows)
        a,=self.accept(dict(subject='星桥',predicate='task',object='周三复测',
                           quote='星桥任务：周三复测',valid_from='2026-04-08'))
        before,=self.read('entity.resolve',dict(query='复测'))
        self.clock.return_value=stamp(9)
        self.accept(dict(subject='星桥',predicate='task',object='周五复测',quote='星桥任务：周三取消，改周五复测',
                         valid_from='2026-04-09',replaces=a['id'],reason='改期',transition=True),key='n2')
        for day,name in [('08','周三复测'),('09','周五复测')]:
            date='2026-04-'+day
            task,=self.read('entity.resolve',dict(query='复测'),validOn=date)
            self.assertEqual((task['name'],task['id']),(name,before['id']))
            task,=workstrand.analyze(self.state()['rows'],'星桥',date)['tasks']
            self.assertEqual((task['workId'],task['done']),(a['id'],False))

    def test_invalidation_notice(self):
        """R3-06 Remove a prerequisite. Explain the block without leaking the predecessor."""
        old,=self.accept(self.owner)
        self.clock.return_value=stamp(9)
        self.accept(dict(self.owner,object='许工',quote='星桥改由许工负责',replaces=old['id'],reason='更正'),key='n2')
        self.clock.return_value=stamp(10)
        self.save([x for x in self.state()['rows'] if x['id']!='n'])
        scope=dict(project='星桥',validOn='2026-04-11',rev=self.state()['rev'])
        for path,request in [('/core',dict(scope=scope,tool='timeline.query',args={})),
                             ('/journal',dict(view='timeline',**scope))]:
            result=s.dispatch(path,request)
            self.assertEqual(result.get('facts',result.get('result')),[])
            alert,=result['invalidations']
            self.assertEqual((alert['note'],alert['reason']),('n2','dependency_unavailable'))
            self.assertNotIn(old['id'],str(alert))
            self.assertNotIn('林工',str(alert))
        self.assertFalse(s.dispatch('/core',dict(scope=dict(scope,ids=[]),tool='timeline.query',args={}))['invalidations'])

    def test_counterevidence(self):
        """D04 A negative statement challenges a fact, never asserts its own replacement."""
        rows=self.state()['rows']
        rows[1]['body']='林工不负责星桥项目。'
        self.save(rows)
        old,=self.accept(self.owner)
        self.clock.return_value=stamp(9)
        counter,=self.accept(dict(self.owner,quote='林工不负责星桥项目',refutes=old['id'],
                                  valid_from='2026-04-09'),key='n2')
        self.assertEqual([r['status'] for r in self.read(validOn='2026-04-08')],['Confirmed'])
        self.assertEqual({r['status'] for r in self.read()},{'Disputed','Counterevidence'})
        self.assertEqual(len(self.read('entity.resolve',dict(query='林工'))),1)
        self.clock.return_value=stamp(10)
        self.accept(dict(retract=counter['id'],reason='纠错'),key='n2')
        self.assertEqual([r['status'] for r in self.read()],['Confirmed'])

    def test_alias_expansion(self):
        """D06 A confirmed, dated project term reaches another note also in a historical view."""
        rows=self.state()['rows']
        rows[0]['body']='恒温箱别名为Thermostat。'
        rows[1]['body']='恒温箱需要再次校准。'
        self.save(rows)
        self.accept(dict(subject='恒温箱',predicate='alias',object='Thermostat',
                         quote=rows[0]['body'],valid_from='2026-04-09'))
        for date in ('2026-04-08','2026-04-09',''):
            found=self.read('memory.search',dict(query='Thermostat'),validOn=date)
            self.assertEqual('n2' in [x['id'] for x in found],date!='2026-04-08')
        self.assertFalse(self.read('memory.search',dict(query='Thermostat'),ids=['n2']))

    def test_paragraph_refresh(self):
        """D07 Only re-extract edited paragraphs of an otherwise unchanged journal."""
        self.config.update(AUTO_WIKI='true',MODEL_NAME='mock',MODEL_URL='http://local',SEMANTIC_FUSION='false')
        row=dict(self.state()['rows'][0],body='夹具仍待复查。\n\n材料送达。')
        seen=[]
        def respond(server,raw,batch,lang):
            seen.append([r['body'] for r in batch])
            return dict(omitted=0,items=[dict(text=t,refs=[dict(id=r['id'],quote=t)])
                for r in batch for t in r['body'].split('\n\n') if t])
        with patch.object(ai,'generate',return_value='{}'),patch.object(ai,'review',side_effect=respond):
            self.save([row])
            self.assertTrue(ai.wiki_once(s))
            seen.clear()
            self.clock.return_value=stamp(9)
            self.save([dict(row,body='夹具仍待复查。\n\n材料退回。')])
            self.assertTrue(ai.wiki_once(s))
            current,prior=ai.editions(s,'星桥')['pages']
            self.assertNotIn('夹具',str(seen))
            self.assertEqual({x['text'] for x in current['items']},{'材料退回。','夹具仍待复查。'})
            self.assertIn('材料送达。',str(prior))
            self.assertFalse(ai.wiki_once(s))


class Answers(unittest.TestCase):
    setUp, ask=delivery.Delivery.setUp, delivery.Delivery.ask

    def test_silent_gap(self):
        """D05 The reviewer itself may forget a second question."""
        for parts in ([],[dict(part='我做什么',indices=[0])]):
            def vote(*_):
                return json.dumps(dict(verdicts=[dict(index=0,verdict='supported')],coverage=parts))
            result=self.ask([self.free],vote)
            self.assertEqual(result['delivery'],'partial')
            self.assertIn('为什么',result['missing'])

    def test_absence_is_unknown(self):
        """R3-04 Even a positive model vote cannot turn missing evidence into a result."""
        for text,quote,blocked in [('设备维护仍未完成','设备维护尚无完成记录',True),
                                   ('设备维护已完成','设备维护尚无完成记录',True),
                                   ('无法确认设备维护是否完成','设备维护尚无完成记录',False),
                                   ('设备维护仍未完成','设备维护仍未完成',False)]:
            with self.subTest(text=text), patch.object(s,'chat',return_value='{"verdicts":[{"index":0,"verdict":"supported"}]}'):
                item=dict(text=text,refs=[dict(id='r',quote=quote)])
                result=ai.adjudicate(s,dict(items=[item],omitted=0),[dict(id='r',body=quote)],{},None)
                self.assertEqual(bool(result['items']),not blocked)

    def test_verifier_reserve(self):
        """D05 A slow retrieval cannot use the entire shared timeout."""
        with patch('time.monotonic',return_value=0),runtime_agent.answer_budget(s):
            total=runtime_agent.remaining(s)
            with runtime_agent.reader_budget(s):
                self.assertLess(runtime_agent.remaining(s),total)
            self.assertEqual(runtime_agent.remaining(s),total)

    def test_synonymous_wiki(self):
        """D07 Merge a repeated, anchored state, never two different objects or events."""
        quote='转接器已签收，验收结论待确认。'
        src={'a':dict(id='a',body=quote,p='澄湖')}
        def claim(text):return dict(text=text,refs=[dict(id='a',quote=quote)])
        a=claim('转接器已签收，验收结论待确认。')
        b=claim('验收状态尚未确认。')
        merged,=fusion.collapse_related([b,a],src)
        self.assertEqual(merged['text'],a['text'])
        self.assertEqual(len(merged['variants']),2)
        for text in ['验收未通过','电机验收待确认','第二次验收待确认']:
            self.assertEqual(len(fusion.collapse_related([a,claim(text)],src)),2)

    def test_explicit_completion_wins(self):
        """D04 A newer cited explicit completion must not be vetoed by an older missing record."""
        item=dict(text='巡检已完成',refs=[dict(id='a',quote='巡检暂无完成记录'),dict(id='b',quote='巡检已完成')])
        self.assertFalse(ai.unsupported_outcome(item))


class Protocol(unittest.TestCase):
    def test_blind_grading(self):
        """D08 Bind each independently annotated claim to a visible excerpt, not the union."""
        from tests import acceptance_v2 as audit
        expected={'owner':[['b']],'reason':[['a']]}
        output=dict(items=[dict(text='延期',refs=[dict(id='a',quote='限制')]),
                           dict(text='许工',refs=[dict(id='b',quote='许工')])],runtime='Hermes Agent',delivery='answered')
        sources={'a':'限制','b':'许工'}
        votes=[dict(reviewer=r,labels=['reason','owner'],supported=[True,True]) for r in ('one','two')]
        score=lambda: audit.adjudicate(expected,output,sources,votes)
        self.assertEqual(score(),'passed')
        votes[0]['labels'].reverse()
        self.assertEqual(score(),'disputed')
        votes[1]['labels'].reverse()
        self.assertEqual(score(),'wrong_evidence')
        votes[1]['reviewer']='one'
        self.assertEqual(score(),'unreviewed')
        output['items'][0]['refs'][0]['quote']='未展示'
        self.assertEqual(score(),'invalid_citation')

    def test_split(self):
        """D08 No project or event chain can straddle partitions. No second first exposure."""
        from tests import acceptance_v2 as audit
        a=dict(tag='a',project='甲',chain='e1',split='development')
        b=dict(tag='b',project='乙',chain='e2',split='blind')
        audit.check_split([a,b])
        for field in ['tag','project','chain']:
            with self.assertRaises(ValueError):
                audit.check_split([a,dict(b,**{field:a[field]})])

    def test_unknown_time(self):
        """D02 An explicitly unknown start cannot be asserted for any business day."""
        from tests.test_core import note
        x=note()
        change=dict(subject='星桥',predicate='phase',object='试用',quote='今天正式进入试用阶段',valid_from=None)
        log,items=facts.revise(x,[change],stamp(9),True,{'n':x})
        self.assertIsNone(items[0]['valid_from'])
        self.assertFalse(facts.visible(dict(x,factLog=log['n']),'2026-04-10'))

    def test_calendar(self):
        """D02 Project zones choose calendar days for implicit current reads."""
        from datetime import datetime, timezone
        instant=datetime(2026,4,8,18,tzinfo=timezone.utc)
        cfg={'PROJECT_TIMEZONES':{'星桥':'+08:00','蓝湾':'UTC'}}
        for project,expected in [('星桥','2026-04-09'),('蓝湾','2026-04-08')]:
            self.assertEqual(facts.project_day(cfg.get,project,instant),expected)

    def test_blind_denominator(self):
        """D08 Never pool order reversals. Unrun and abstention stay distinct."""
        from tests import acceptance_v2 as audit
        self.assertEqual(audit.adjudicate({}, {}, {}, []),'not_run')
        self.assertEqual(audit.adjudicate({},dict(runtime='Hermes Agent',delivery='insufficient',items=[]),{},[]),'unread')
        result=dict(runtime='Hermes Agent',delivery='insufficient',items=[],audit=[dict(valid=True)])
        self.assertEqual(audit.adjudicate({},result,{},[]),'abstained')
        self.assertEqual(audit.adjudicate({'x':[['a']]},result,{},[]),'incomplete')
        result['fallback']=True
        self.assertEqual(audit.adjudicate({},result,{},[]),'runtime_error')
        self.assertEqual(audit.tally(['a','b'],{'a':'disputed'}),{'disputed':1,'not_run':1})
        with self.assertRaises(ValueError):
            audit.tally(['a','a'],{})

    def test_two_independent_keys(self):
        """D08 Resolve source disagreements before the first real run, never discard a case."""
        from tests import acceptance_v2 as audit
        task=dict(tag='a',project='甲',chain='1',split='blind',records=[
            dict(id='x',body='a',p='甲'),dict(id='y',body='b',p='甲')])
        keys=[dict(reviewer=name,labels={'a':{'fact':[['x','y']]}}) for name in ('a','b')]
        self.assertEqual(audit.consensus([task],keys),keys[0]['labels'])
        keys[0]['labels']['a']['fact']=[['x']]
        with self.assertRaises(ValueError):
            audit.consensus([task],keys)

    def test_scope_alias_ambiguous(self):
        """D06 Ambiguous names must not expand to either of two unrelated entities."""
        from backend import work_memory as wm
        def note(key,name):
            return dict(id=key,p='P',body=name,title='',factLog=[dict(id=key,subject=name,object='A1',
                predicate='alias',known_to='',valid_from='2026-01-01',valid_to='',status='Confirmed')])
        data=[note('a','甲方'),note('b','乙方')]
        self.assertFalse(wm.alias_matches(data,{r['id']:r for r in data},'A1','2026-02-01'))

    def test_full_trace_controls(self):
        """D08 Successful delivery needs a real request, actual exposure and a completed run."""
        from tests.acceptance_v2 import trace_status
        task=dict(tag='t',project='P',question='收货？',chain='t',split='blind',cutoff='2026-02-22',
                  records=[dict(id='a',p='P',day='2026-02-22',title='P',body='到货')])
        output=dict(runtime='Hermes Agent',delivery='answered',audit=[dict(valid=True)],
                    items=[dict(text='到货',refs=[dict(id='a',quote='到货')])])
        trail=[dict(event='begin',tag='t',question='收货？'),dict(event='request',attempt=1),
               dict(event='response',attempt=1,choices=[dict(content='到货')]),
               dict(event='verify',visible=task['records']),dict(event='result',value=output),
               dict(event='complete',executed=True,requests=1)]
        votes=[dict(reviewer=n,labels=['receipt'],supported=[True]) for n in ('A','B')]
        def grade(events):
            return trace_status(task,{'receipt':[['a']]},events,votes)
        self.assertEqual(grade(trail),'passed')
        self.assertEqual(grade(trail[1:]),'runtime_error')
        self.assertEqual(grade(trail[:-1]),'runtime_error')
        self.assertEqual(grade(trail[:3]+trail[4:]),'invalid_citation')
        self.assertEqual(grade([dict(event='verify',visible=[dict(id='b',body='到货')])]+trail),'scope_error')


class Boundaries(unittest.TestCase):
    setUp,state,save=fx.Refactor.setUp,fx.Refactor.state,fx.Refactor.save
    accept,read=fx.Refactor.accept,fx.Refactor.read

    def test_undated_history(self):
        """D02 Undated facts remain auditable without acquiring a start date by default."""
        a,=self.accept(dict(self.owner,valid_from=None))
        self.assertEqual(self.read(),[])
        history=self.read('revision.history',dict(id='n'))
        self.assertEqual(history,[dict(id=a['id'],status='Undated',valid_from=None)])
        self.assertFalse(self.read('revision.history',dict(id='n'),validOn='2026-04-08'))
        with self.assertRaises(ValueError):
            self.accept(dict(self.owner,valid_from=None,valid_to='2026-04-20'))

    def test_fixed_zone(self):
        """D02 Fixed offsets work on bare Windows Python without an installed IANA database."""
        from datetime import datetime,timezone
        cfg={'PROJECT_TIMEZONES':{'P':'+08:00'}}
        dt=datetime(2026,4,8,18,tzinfo=timezone.utc)
        self.assertEqual(facts.project_day(cfg.get,'P',dt),'2026-04-09')
        with self.assertRaises(ValueError):
            facts.project_day(cfg.get,'P',dt.replace(tzinfo=None))
        cfg['PROJECT_TIMEZONES']['P']='Not/AZone'
        with self.assertRaises(ValueError):
            facts.project_day(cfg.get,'P',dt)

    def test_challenged_proof(self):
        """D04 A valid counter cannot create an owner or independently prove downstream claims."""
        rows=self.state()['rows']
        rows[1]['body']='林工不负责星桥。'
        rows.append(dict(rows[0],id='z',body='星桥批准开工。'))
        self.save(rows)
        a,=self.accept(self.owner)
        self.clock.return_value=stamp(9)
        self.accept(dict(subject='星桥',predicate='decision',object='开工',valid_from='2026-04-08',
                         quote='星桥批准开工',supportGroups=[[a['id']]]),key='z')
        self.clock.return_value=stamp(10)
        with self.assertRaises(ValueError):
            self.accept(dict(self.owner,refutes='invalid',quote='林工不负责星桥'),key='n2')
        b,=self.accept(dict(self.owner,refutes=a['id'],quote='林工不负责星桥'),key='n2')
        self.assertEqual(self.read(ids=['n2']),[])
        self.assertFalse(facts.related(self.state()['rows'],'林工','2026-04-12'))
        report=workstrand.analyze(self.state()['rows'],'星桥','2026-04-12')
        self.assertFalse([e for e in report['entities'] if e['type']=='Person'])
        self.assertTrue(any(i.get('kind')=='counterevidence' for i in report['issues']))
        self.assertFalse([x for x in self.read() if x['predicate']=='decision'])
        self.clock.return_value=stamp(11)
        with self.assertRaises(ValueError):
            self.accept(dict(self.owner,replaces=b['id'],reason='错误纠正'),key='n')
        self.accept(dict(retract=b['id'],reason='纠错'),key='n2')
        self.assertEqual({r['predicate'] for r in self.read()},{'decision','owner'})

    def test_partial_generic(self):
        """D05 Punctuation and conjunctions should give the same missing aspect."""
        for q in ('请说明负责人与原因，为什么延期？','谁负责以及为什么延期？','谁负责，为什么延期？'):
            part='谁负责' if '谁负责' in q else '请说明负责人与原因'
            self.assertIn('为什么延期',ai.coverage(q,[dict(part=part,indices=[0])],{0:'supported'})['missing'])


class OfflineRehearsal(unittest.TestCase):
    def test_trial_sequence(self):
        """D08 Four isolated chains, both orders, independent keys, no provider or credentials."""
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from scripts import accept_v2 as runner
        from tests import blind_issuer as issuer
        tasks=[dict(tag=f'I0{i}',project=f'P{i}',question='状态如何？',
                    records=[dict(id=f'r{i}-{j}',p=f'P{i}',body=f'事件{i}-{j}') for j in range(4)])
               for i in range(1,5)]
        def author(root):
            raw=issuer.encode(dict(tasks=tasks))
            (root/'sealed.json').write_bytes(raw)
            (root/'fingerprint').write_text(issuer.digest(raw),encoding='ascii')
            (root/'attempts').mkdir()
        with TemporaryDirectory() as temp,patch.object(runner.trial,'author',side_effect=author), \
                patch.object(runner.parallel_review,'run') as submit,patch.object(runner,'layers') as layers, \
                patch.object(runner.dx.ev.nvidia_key,'obtain',side_effect=AssertionError('Credentials forbidden')):
            root=Path(temp)/'synthetic'
            runner.freeze(root,72)
            self.assertNotIn('labels',str(runner.cases(root)))
            for i in (1,2):
                runner.write(root/f'key-{i}.json',dict(reviewer='reviewer'+str(i),labels={
                    'I01':{'x':[['r1-0']]},'I02':{'y':[['r2-2']]},'I03':{'z':[['r3-1']]},'I04':{}}))
            runner.run(root,'unused')
            self.assertEqual([c.kwargs['workers'] for c in submit.call_args_list],[1,2,2,1])
            self.assertEqual(layers.call_count,1)
            result=runner.report(root)
            for stage in ['first','control']:
                self.assertEqual(result[stage]['counts'],{'not_run':4})
            self.assertEqual(result['requests'],0)
            with self.assertRaises(FileExistsError):
                runner.run(root,'unused')
            (root/'limit').write_text('73')
            with self.assertRaises(ValueError):
                runner.verify(root)


class WikiConsistency(unittest.TestCase):
    def test_rephrased_same_day_status(self):
        """D07 Equal subject, project, state and date can carry two separate original citations."""
        records={'a':dict(id='a',p='P',day='2026-04-03',body='红盒验收结论待确认'),
                 'b':dict(id='b',p='P',day='2026-04-03',body='红盒验收状态尚未确认')}
        def collapse():
            claims=[dict(text=x['body'],refs=[dict(id=k,quote=x['body'])]) for k,x in records.items()]
            return fusion.collapse_related(claims,records)
        merged,=collapse()
        self.assertEqual({r['id'] for r in merged['refs']},{'a','b'})
        self.assertEqual(len(merged['variants']),2)
        direct=merged['variants'][0]
        self.assertEqual(fusion.pending_paraphrases([direct,direct],records),[direct,direct])
        b=records['b']
        for change in (dict(p='Q'),dict(day='2026-04-04'),dict(day=''),dict(_bindings={'红盒':'r'}),dict(body='蓝盒验收尚未确认'),
                       dict(body='红盒验收未通过'),dict(body='红盒第二次验收尚未确认'),
                       dict(body='红盒验收尚未确认，需签字')):
            records['b']=dict(b,**change)
            self.assertEqual(len(collapse()),2)

    def test_no_prompt_replay_across_parts(self):
        """D05 A single word repeated in two questions cannot establish separate coverage."""
        result=ai.coverage('谁负责，谁复核？',[dict(part='谁',indices=[0])],{0:'supported'})
        self.assertNotEqual(result['coverage'],'reported')


class FrozenControls(unittest.TestCase):
    def test_reissued_chain(self):
        """D08 Reassigning IDs or renaming a project does not make old events blind."""
        from tests.acceptance_v2 import check_split
        a=dict(tag='d',project='甲',chain='a',split='development',records=[
            dict(id='a1',body='甲签收样品。'),dict(id='a2',body='复检 A 件')])
        b=dict(tag='h',project='乙',chain='b',split='blind',records=[
            dict(id='x1',body='乙签收样品。'),dict(id='x2',body='复检Ａ件')])
        with self.assertRaises(ValueError):
            check_split([a,b])
        b['records'][1]['body']='复检Ｂ件'
        check_split([a,b])

    def test_broken_trace(self):
        """D08 Empty responses, unmatched attempts or evidence after delivery give no credit."""
        from tests.acceptance_v2 import trace_status
        task=dict(tag='Q',project='甲',question='状态？',records=[dict(id='a',p='甲',body='已签收')])
        item=dict(text='已签收',refs=[dict(id='a',quote='已签收')])
        output=dict(runtime='Hermes Agent',delivery='answered',items=[item])
        votes=[dict(reviewer=n,labels=['ok'],supported=[True]) for n in ('A','B')]
        trail=[dict(event='begin',tag='Q',question='状态？'),dict(event='request',attempt=4),
               dict(event='response',attempt=4,choices=[dict(content='已签收')]),
               dict(event='verify',visible=task['records']),dict(event='result',value=output),
               dict(event='complete',executed=True,requests=1)]
        def score(events):
            return trace_status(task,{'ok':[['a']]},events,votes)
        self.assertEqual(score(trail),'passed')
        for bad in (trail[:2]+trail[3:],trail[:4]+[trail[4],trail[3],trail[5]],
                    trail[:3]+trail[2:],trail[:3]+[trail[4],trail[3],trail[5]],
                    [dict(trail[0],tag='R')]+trail[1:]):
            with self.subTest(bad=bad):
                self.assertEqual(score(bad),'runtime_error')
        for pos,key,value in ((2,'choices',[]),(2,'attempt',3),(5,'requests',2)):
            broken=trail.copy()
            broken[pos]=dict(trail[pos],**{key:value})
            self.assertEqual(score(broken),'runtime_error')

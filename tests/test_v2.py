"""Synthetic V2 controls. The expectations are independent of retrieval and agent output."""
import unittest
from scripts import audit_evaluation as audit
from tests import core_eval as ev, retrieval_eval as retrieval


class Calibration(unittest.TestCase):
    def test_polarity(self):
        """G01–08 同一引文替换措辞、极性和不确定性，不能靠关键词通过。"""
        for row in audit.grader_cases():
            with self.subTest(row=row):
                self.assertEqual(row['actual'],row['expected'])

    def test_pair(self):
        """G09–10 两个真实引文只交换归属，必须精确发现两处错引。"""
        for row in audit.swapped_citations():
            self.assertEqual(row['citation_errors'],2 if row['swapped'] else 0)
            self.assertEqual(row['actual'],row['expected'])

    def test_boundaries(self):
        """G11 人名缺失、错引、伪造、额外结论、未完成、服务失败不能得分，陌生表述留待复核。"""
        def grade(text,quote='景工负责云汀值班',failed=False):
            return ev.judge('backfill',[dict(text=text,refs=[dict(id='late',quote=quote)])],['late'],failed)
        for text in ('没有景工负责','景工负责，已经验收通过','景工和另一人',''):
            self.assertFalse(grade(text)['passed'],text)
        self.assertFalse(grade('景工','景工负责别的项目')['passed'])
        self.assertEqual(grade('景工',failed=True)['verdict'],'runtime_error')
        self.assertEqual(grade('此班次由景工接手')['verdict'],'review')
        self.assertTrue(grade('景工负责云汀值班')['passed'])

    def test_counter(self):
        """G13 相同图信息带回关联报告，暂停为启动的反证，不能泄漏已经撤销的启动记录。"""
        for historical in (False,True):
            report=retrieval.repository(historical=historical)
            by_id={r['id']:r for r in report['details']}
            self.assertEqual(set(by_id['L02']['pred']),{'Lb','Le'})
            self.assertEqual(by_id['L13']['counter'],['Lg'])
            self.assertFalse(by_id['L13']['irrelevant'])
            self.assertFalse(any(row['leaks'] for row in by_id.values()))
    def test_ranking(self):
        """G12 第 2 名命中两个金标之一，第四名不计；重复来源应报错。"""
        v=retrieval.metric(['x','a','y','b'],['a','b'])
        self.assertEqual((v['recall'],v['rr']),(.5,.5))
        self.assertAlmostEqual(v['ndcg'],.386852807)
        with self.assertRaises(ValueError):
            retrieval.metric(['a','a'],['a'])


from tests import test_refactor as fixtures
from backend import facts, work_memory, tools, intelligence
from tests.test_core import stamp


class CoreV2(unittest.TestCase):
    setUp=fixtures.Refactor.setUp
    state, save, accept, read=(fixtures.Refactor.state,fixtures.Refactor.save,
                               fixtures.Refactor.accept,fixtures.Refactor.read)

    def test_sealed(self):
        """P5 新项目同一编号跨月更正，重启后旧视图不能包含新编号，互换答案与引文不能通过。"""
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp,patch.object(audit.s,'DATA',Path(tmp)):
            ev.sealed_snapshot(self.clock)
            for tag,day,known,*_ in ev.CASES[-2:]:
                rows=self.read('evidence.get',{'id':'seal'},project='雪松',validOn=day,knownAt=ev.instant(known))
                self.assertEqual(rows[0]['body'],ev.SEALS[tag])
                for k,quote in ev.SEALS.items():
                    items=[dict(text=quote.split()[1].rstrip('。'),refs=[dict(id='seal',quote=quote)])]
                    self.assertEqual(ev.judge(tag,items,['seal'],False)['passed'],k==tag)

    def test_lineage(self):
        """P0 删除交接链的中间原文后，Core、时间线、Wiki 不确认后任，也不恢复前任。"""
        for result in audit.lineage():
            self.assertFalse(result['failed'],result)

    def test_independent(self):
        """P0 独立签字确认的继任不依赖旧依据，删除前任不撤销独立确认。"""
        first,=self.accept(self.owner)
        self.clock.return_value=stamp(9)
        self.accept(dict(self.owner,object='许工',quote='星桥改由许工负责',replaces=first['id'],
                         reason='独立签字确认',independent=True),key='n2')
        self.save([r for r in self.state()['rows'] if r['id']!='n'])
        self.assertEqual([r['object'] for r in self.read()],['许工'])
        self.assertEqual(self.read(knownAt=stamp(8))[0]['object'],'林工')

    def test_support(self):
        """P0 两组替代依据中有一组完整即可，撤回最后一组时撤下结论。"""
        a,b=self.accept(self.owner,self.phase)
        self.clock.return_value=stamp(9)
        with self.assertRaises(ValueError):
            self.accept(dict(self.owner,predicate='decision',object='许工',quote='星桥改由许工负责',
                             supportGroups=[[b['id']]]),key='n2')
        self.accept(dict(self.owner,subject='星桥',predicate='decision',valid_from='2026-04-08',object='许工',quote='星桥改由许工负责',
                         supportGroups=[[a['id']],[b['id']]]),key='n2')
        for t,k in enumerate((a,b),10):
            self.clock.return_value=stamp(t)
            self.accept(dict(retract=k['id'],reason='撤回'))
            self.assertEqual(any(f['predicate']=='decision' for f in self.read()),t==10)

    def test_backdate_range(self):
        """P1 8 日补录 5 日事实，在 5–6 日范围查 9 日视图只允许看到早期片段。"""
        self.accept(self.owner,self.phase)
        kw=dict(start='2026-04-05',end='2026-04-06',validOn='2026-04-09')
        self.assertEqual([r['object'] for r in self.read(**kw)],['林工'])
        self.assertEqual(self.read(**kw,knownAt=stamp(7)),[])
        self.assertEqual(self.read(**kw,knownAt='2026-04-09T02:00:00+08:00'),self.read(**kw))

    def test_namesakes(self):
        """P2 两条同名记录保留独立出处；主动绑定后才合并，改名沿用被绑定的身份。"""
        rows=self.state()['rows']
        rows[1]['body']='林工负责试验。林涛负责试验。'
        self.save(rows)
        a,=self.accept(self.owner)
        b,=self.accept(dict(self.owner,quote='林工负责试验'),key='n2')
        def find(name):
            return self.read('entity.resolve',dict(query=name))
        names=find('林工')
        self.assertEqual({r['source'] for r in names},{'n','n2'})
        self.assertTrue(all(r['ambiguous'] for r in names))
        original=next(r['id'] for r in names if r['source']=='n')
        import workstrand
        def graph():
            report=workstrand.analyze(self.state()['rows'],'星桥','2026-04-12')
            return {r['id'] for r in report['entities'] if r['type']=='Person'}
        self.assertEqual(graph(),{r['id'] for r in names})
        self.clock.return_value=stamp(9)
        self.accept(dict(self.owner,quote='林涛负责试验',object='林涛',identityOf=a['id'],
                         replaces=b['id'],reason='核对后更名'),key='n2')
        self.assertEqual(find('林涛')[0]['id'],original)
        self.assertFalse(find('林工')[0]['ambiguous'])
        self.assertEqual({f['status'] for f in self.read()},{'Confirmed'})
        self.assertEqual(graph(),{original})
        linked=next(f for f in self.read() if f.get('identityOf'))
        self.clock.return_value=stamp(10)
        self.accept(dict(self.owner,quote='林工负责试验',replaces=linked['id'],reason='撤销错误合并',
                         restoreIdentity=True),key='n2')
        self.assertEqual(graph(),{r['id'] for r in names})

    def test_packet(self):
        """P3 检索返回可见来源版本、排序通道和截断状态，外部不可见来源无元数据。"""
        session=work_memory.EvidenceSession(audit.s,work_memory.Scope.parse(dict(project='星桥')),self.state()['rev'])
        reader=tools.Reader(session)
        row=reader.respond('look_up',{'query':'林工'})['records'][0]
        self.assertEqual(row['sourceVersion'],1)
        self.assertIn('lexical',row['ranks'])
        self.assertFalse(row['truncated'])
        self.assertEqual(reader.respond('open_record',{'id':'out'})['records'],[])

    def test_paragraph(self):
        """P4 同源两段只撤销一段，保留另一段及手写原文，重复核验保持幂等。"""
        self.accept(self.owner,self.phase)
        def publish():
            intelligence.fact_paragraphs(page,intelligence.groups(self.state()['rows'])['星桥'])
            return {r['factId']:r['dependency'] for r in page['items'] if 'factId' in r}
        page=dict(items=[],manual='手写  记录')
        original=publish()
        self.assertEqual(len(original),2)
        self.clock.return_value=stamp(10)
        self.accept(dict(retract=next(iter(original)),reason='失效'))
        current=publish()
        self.assertEqual(len(current),1)
        self.assertEqual(publish(),current)
        self.assertEqual(len(page['items']),1)
        self.assertEqual(page['manual'],'手写  记录')

    def test_expiry(self):
        """P1 来源有效期右端不含当天。到期即撤销依赖背书，历史查询依然可以还原。"""
        a,=self.accept(dict(self.owner,valid_to='2026-04-10'))
        self.clock.return_value=stamp(9)
        self.accept(dict(self.owner,predicate='decision',object='许工',quote='星桥改由许工负责',
                         supportGroups=[[a['id']]]),key='n2')
        for day,count in [('09',2),('10',0),('09',2)]:
            self.assertEqual(len(self.read(validOn='2026-04-'+day)),count)

    def test_publish_cycle(self):
        """P4–P5 保存并发布后断开模型，删除依据，重启核对旧版和手写区，再恢复发布并与全量计算比较。"""
        from unittest.mock import patch
        self.config.update(AUTO_WIKI='true',MODEL_NAME='fixture',MODEL_URL='http://local',SEMANTIC_FUSION='false')
        rows=[r for r in self.state()['rows'] if r['p']=='星桥']
        manual='第一段  原文\\n保留标点。'
        rows.append(dict(rows[0],id='manual',wiki=True,body=manual))
        self.save(rows)
        self.accept(self.owner,self.phase)
        def review(s,raw,batch,lang):
            return dict(omitted=0,items=[dict(text=r['body'],refs=[dict(id=r['id'],quote=r['body'])]) for r in batch])
        def publish():
            with patch.object(fixtures.runtime_agent,'run_hermes',return_value='{}'),patch.object(intelligence,'review',side_effect=review):
                self.assertTrue(intelligence.wiki_once(audit.s))
                self.assertFalse(intelligence.wiki_once(audit.s))
        publish()
        old,=intelligence.editions(audit.s,'星桥')['pages']
        self.assertTrue(old['current'])
        self.assertEqual(len(old['dependencies']),len(old['items']))
        self.config['AUTO_WIKI']='false'
        self.clock.return_value=stamp(10)
        self.save([r for r in self.state()['rows'] if r['id']!='n'])
        audit.s.setup()
        previous,=intelligence.editions(audit.s,'星桥')['pages']
        self.assertFalse(previous['current'])
        self.assertFalse(previous['editable'])
        self.assertEqual(previous['items'],old['items'])
        self.assertEqual([r['body'] for r in self.state()['rows'] if r['id']=='manual'],[manual])
        self.config['AUTO_WIKI']='true'
        with audit.s.db() as c:
            intelligence.queue(audit.s,c,self.state()['rows'])
        publish()
        new,old= intelligence.editions(audit.s,'星桥')['pages']
        self.assertTrue(new['current'])
        self.assertNotIn('林工',str(new['items']))
        self.assertEqual(new['items'],review(None,None,intelligence.groups(self.state()['rows'])['星桥'],None)['items'])
        self.assertEqual(new['paragraphDelta']['removed'],2)

    def test_flow_control(self):
        """P5 给定证据与自主取证用相同判定，启动、暂停、伪引文应可区分。"""
        from tests import v2_flow as flow
        ref=dict(id='stop',quote=flow.SOURCE)
        for text,proof,verdict in [('已暂停',ref,'accepted'),('已启动',ref,'rejected'),
                                   ('已暂停',dict(ref,quote='已经暂停'),'bad_reference'),
                                   ('暂停中',ref,'review')]:
            self.assertEqual(flow.check([dict(text=text,refs=[proof])]),verdict)

    def test_model_flow_offline(self):
        """P5 回放固定输出覆盖给定证据、自主工具调用、预览、确认保存、发布、重启。"""
        from tests import v2_flow as flow
        from unittest.mock import patch
        from tests.review_fixture import supported
        import json
        def respond(server,instruction,payload,schemas,invoke):
            if instruction==intelligence.REVIEW:
                return supported(payload)
            data=json.loads(payload) if isinstance(payload,str) else payload
            if 'draft' in data:
                return json.dumps(dict(items=[dict(text=flow.DRAFT,project='北桐',evidence='北桐完成了夹具复检',
                       fields=[dict(name='waiting',quote='等待承运方补发回执')],facts=[])]))
            if invoke and 'question' in data:
                # Bind the scripted answer to the complete question, not a chosen keyword.
                invoke('look_up',{'query':data['question']})
            return json.dumps(dict(items=[dict(text='已暂停',refs=[dict(id='stop',quote=flow.SOURCE)])]))
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder,patch.object(audit.s,'DATA',Path(folder)),patch.object(
                fixtures.runtime_agent,'run_hermes',side_effect=respond):
            self.config.update(MODEL_NAME='fixture',MODEL_URL='http://local',DRAFT_MEMORY=True)
            flow.run(ev.Broker(Path(folder),''),Path(folder))
            report=json.loads((Path(folder)/'flow.json').read_text())
            self.assertEqual([r['verdict'] for r in report['stages']],['accepted']*5,report)

    def test_record_contract(self):
        """P3 普通问答只展示一套引用示例，逐字引文与行号混用仍应拒绝。"""
        from unittest.mock import patch
        self.config.update(MODEL_URL='http://local',MODEL_NAME='fixture')
        seen=[]
        def respond(server,instruction,payload,schemas,invoke):
            seen.append(instruction)
            # The answer reader must see n before expansion.
            invoke('look_up',dict(query=payload['question']))
            row=invoke('open_record',dict(id='n'))[0]
            return fixtures.json.dumps(dict(items=[dict(text='测试',refs=[dict(row['citation'],quote='伪造')])]))
        with patch.object(fixtures.runtime_agent,'run_hermes',side_effect=respond):
            result=audit.s.dispatch('/agent',dict(q='负责人',project='星桥',rev=1,use=True))
        self.assertEqual(result['items'],[])
        self.assertEqual(result['rejections'],{'quote':1})
        self.assertNotIn('来自标题或正文的逐字连续引文',seen[0])
        self.assertIn('不能添加 quote',seen[0])

    def test_scoped_support(self):
        """P0 只选后继记录而未授权其必要依据，当前视图和历史快照都不可确认结论。"""
        a,=self.accept(self.owner)
        self.clock.return_value=stamp(9)
        self.accept(dict(self.owner,predicate='decision',object='许工',quote='星桥改由许工负责',
                         supportGroups=[[a['id']]]),key='n2')
        for options in [{},{'validOn':'2026-04-10','knownAt':stamp(10)}]:
            self.assertEqual(self.read(ids=['n2'],**options),[])
            self.assertEqual(len(self.read(ids=['n','n2'],**options)),2)

    def test_snapshot_index(self):
        """P3 创建查询后修改记录，旧会话不能跨修订读取更新后的实时索引。"""
        session=work_memory.EvidenceSession(audit.s,work_memory.Scope.parse(dict(project='星桥')),self.state()['rev'])
        rows=self.state()['rows']
        rows[0]['body']='改写原文'
        self.save(rows)
        with self.assertRaises(ValueError):
            session.lookup('改写原文')

    def test_concurrent_preview(self):
        """R2-02 历史预览期间并发保存另一条记录，过期预览报错且不产生额外写入。"""
        from unittest.mock import patch
        from tests.test_core import note
        self.config.update(DRAFT_MEMORY=True)
        def respond(*args):
            self.save(self.state()['rows']+[note('other')])
            return fixtures.json.dumps(dict(items=[dict(text='星桥例会',project='星桥',fields=[],facts=[],evidence='星桥')]))
        with patch.object(fixtures.runtime_agent,'run_hermes',side_effect=respond):
            with self.assertRaisesRegex(ValueError,'Workspace changed'):
                audit.s.dispatch('/suggest',dict(draft='星桥例会',version=3,memory=True,agent=True,
                                                selected='星桥',projects=['星桥'],rev=1))
        self.assertEqual(self.state()['rev'],2)
        self.assertEqual(len(self.state()['rows']),4)
        with audit.s.db() as c:
            self.assertTrue(fixtures.mem.snapshot(c)['ok'])

    def test_unplugged_upgrade(self):
        """R7-01 隔离旧版数据，禁用模型后编辑并重启两次，仍可检索新版和回查原文。"""
        from unittest.mock import patch
        from tests.test_core import note
        with audit.s.db() as c:
            c.execute('PRAGMA user_version=0')
        with patch.object(fixtures.runtime_agent,'run_hermes',side_effect=AssertionError('network')):
            audit.s.setup()
            self.clock.return_value=stamp(10)
            row=dict(note(),body='离线修订可查',versions=[note()])
            self.save([row])
            for _ in range(2):
                audit.s.setup()
                self.assertEqual(self.state()['rev'],2)
                self.assertEqual(self.read('memory.search',{'query':'离线修订'})[0]['body'],row['body'])
                self.assertEqual(self.read('evidence.get',{'id':'n'},knownAt=stamp(9))[0]['body'],note()['body'])

    def test_wiki_dispute(self):
        """R5-03 跨批次登记不同负责人，再以第三份原文更正，争议双方保留出处，更新不覆盖旧版本。"""
        from unittest.mock import patch
        from tests.test_core import note
        self.config.update(AUTO_WIKI='true',MODEL_NAME='fixture',MODEL_URL='http://local',SEMANTIC_FUSION='false')
        rows=[r for r in self.state()['rows'] if r['p']=='星桥']
        self.save(rows)
        self.accept(self.owner)
        self.clock.return_value=stamp(9)
        b,=self.accept(dict(self.owner,quote='星桥改由许工负责',object='许工'),key='n2')
        def publish():
            with patch.object(fixtures.runtime_agent,'run_hermes',return_value='{"items":[]}'):
                self.assertTrue(intelligence.wiki_once(audit.s))
            return intelligence.editions(audit.s,'星桥')['pages']
        first,=publish()
        self.assertEqual([i['dependency']['status'] for i in first['items']],['Disputed']*2)
        self.assertEqual(set(first['sources']),{'n','n2'})
        self.clock.return_value=stamp(10)
        self.save(self.state()['rows']+[dict(note('n3'),body='林工签字确认')])
        self.accept(dict(self.owner,replaces=b['id'],reason='复核名单',quote='林工签字确认'),key='n3')
        new,previous=publish()
        self.assertEqual(previous['items'],first['items'])
        self.assertEqual([i['dependency']['status'] for i in new['items']],['Confirmed']*2)
        self.assertEqual(set(new['sources']),{'n','n3'})

    def test_review_pairs(self):
        """P5 对每份证据提供一正一反两个结论，交换顺序不应改变评分，畸形投票必须失败。"""
        from tests import v2_reviewer as check
        from unittest.mock import patch
        from pathlib import Path
        import tempfile,json
        with tempfile.TemporaryDirectory() as tmp,patch.object(audit.s,'DATA',Path(tmp)):
            self.clock.return_value=ev.instant('2025-01-01')
            audit.s.setup()
            ev.populate(self.clock)
            for i,(key,day,known,labels) in enumerate(check.PAIRS):
                def vote(instruction,packet):
                    data=json.loads(packet)
                    self.assertEqual(data['records'][0]['id'],key)
                    self.assertEqual(data['snapshot']['validOn'],day)
                    self.assertNotIn('Z81',packet)
                    return json.dumps(dict(verdicts=[dict(index=c['index'],
                        verdict='supported' if c['text']==labels[0] else 'contradicted') for c in data['claims']]))
                with patch.object(audit.s,'chat',side_effect=vote):
                    self.assertEqual(check.control(i),[True,False])
                with patch.object(audit.s,'chat',return_value='{}'),self.assertRaises(intelligence.ReviewFormatError):
                    check.control(i)

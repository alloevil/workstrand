"""D06. Frozen retrieval regression, contrastive controls and evidence checks. No network."""
from unittest import TestCase
from unittest.mock import patch
from types import SimpleNamespace

from backend import intelligence, memory_engine, work_memory
from tests import retrieval_eval as bench


class CitedSubject(TestCase):
    def test_reordered_causes_and_denials_require_the_same_object(self):
        fixtures = [
            ('朝霞队集训是否开始？', '晚霞队集训尚未开始。', '集训未开始。', True),
            ('朝霞队集训是否开始？', '朝霞队集训尚未开始。', '集训未开始。', False),
            ('朝霞队集训是否开始？', '该队集训尚未开始。', '集训未开始。', False),
            ('8号球场是否发生积水？', '八号球场未发生积水。', '8号球场未发生积水。', False),
            ('08号球场是否发生积水？', '八号球场未发生积水。', '08号球场未发生积水。', True),
            ('山泉水瓶推迟装箱是什么原因？', '推迟装箱山泉油瓶，因为外箱未到。', '外箱未到', True),
            ('山泉水瓶推迟装箱是什么原因？', '推迟装箱山泉水瓶，因为外箱未到。', '外箱未到', False),
            ('山泉水瓶推迟装箱因为什么？', '推迟装箱山泉油瓶，因为纸箱到货晚。', '纸箱到货晚', True),
            ('主楼电梯为何停运？', '副楼电梯的停运原因是零件磨损。', '主楼电梯因零件磨损而停运。', True),
            ('主楼电梯为何停运？', '主楼电梯的停运原因是零件磨损。', '零件磨损', False),
            ('上游码头为什么推迟装船？', '下游码头正常装船，并未延期。', '上游码头没有推迟装船。', True),
            ('上游码头为什么推迟装船？', '上游码头正常装船，并未延期。', '上游码头没有推迟装船。', False),
            ('上游码头为什么推迟装船？', '下游码头正常装船，上游码头未延期。', '上游码头没有推迟装船。', False),
            ('上游码头为什么推迟装船？', '其他码头正常装船，并未延期。', '是否推迟未知。', False),
            ('北港灯架拆除的原因是什么？', '拆除北港支架是因为基座开裂。', '基座开裂', True),
            ('北港灯架拆除的原因是什么？', '拆除北港灯架是因为基座开裂。', '基座开裂', False),
            ('蓝区阀门为何停用？', '由于漏气，绿区阀门停用。', '蓝区阀门因漏气停用。', True),
            ('蓝区阀门为何停用？', '由于漏气，蓝区阀门停用。', '漏气', False),
            ('蓝区阀门为何停用？', '由于漏气，该阀门停用。', '漏气', False),
            ('蓝区阀门为何停用？', '蓝区阀门和绿区阀门因漏气停用。', '漏气', False),
            ('北场为什么积水？', '南场没有发生积水。', '北场未发生积水。', True),
            ('北场为什么积水？', '北场没有发生积水。', '北场未发生积水。', False),
            ('北场为什么积水？', '该场没有发生积水。', '北场未发生积水。', False),
            ('北港灯架拆除的原因是什么？', '北港支架因老化更换。', '老化', False),
            ('北港灯架为何拆除？', '北港支架（又名北港灯架）因为老化拆除。', '老化', False),
        ]
        for q, source, text, swapped in fixtures:
            row = dict(title='', body=source, p='港区')
            s = SimpleNamespace(visible={}, notes={}, used={'r':row}, resolve=lambda _: [],
                                scope=SimpleNamespace(project='港区'), effective={})
            evidence = work_memory.AnswerEvidence(s, q)
            item = dict(text=text, refs=[dict(id='r',quote=source)])
            with self.subTest(question=q, source=source):
                self.assertEqual(evidence.substituted_subject(item), swapped)


class WeakLeadEvidence(TestCase):
    report = '用户反馈控制板损坏。'
    weak = ({'related': 1}, {'relation': 1}, {'entity': 1}, {'relation': 1, 'entity': 2},
            {'related': 1, 'relation': 2, 'entity': 3})
    unknown = ({'unknown': 1}, {'lexcial': 1}, {'related': 1, 'unknown': 2},
               {'lexical': 1, 'unknown': 2}, {'aliasLead': 1, 'unknown': 2})

    def review(self, rows, text, refs, keep):
        model = SimpleNamespace(chat=lambda *_: '{"verdicts":[{"index":0,"verdict":"supported"}]}')
        rejected = {}
        item = dict(text=text, refs=refs)
        result = intelligence.review(model, memory_engine.wire(dict(items=[item])), rows, rejections=rejected)
        self.assertEqual(result['items'], [item] if keep else [])
        self.assertEqual(rejected, {} if keep else {'insufficient': 1})

    def test_malformed_ranks_cannot_authorize_a_claim_or_proof(self):
        row = dict(id='a', p='苔石', day='2026-03-01', title='', body=self.report, closed=[self.report])
        refs = [dict(id='a', quote=self.report)]
        raw = memory_engine.wire(dict(items=[dict(frame=dict(op='closed'), refs=refs)]))
        direct = [dict(ranks={name: 1}) for name in ('lexical', 'vector', 'terminology', 'alias')]
        for metadata, keep in [(v, True) for v in ({}, {'ranks': {}}, *direct)] + [
                (dict(ranks=value), False) for value in (
                    *self.unknown, None, [], [{}], 'lexical', 1, {1: 1}, {'': 1}, {'  ': 1},
                    {'lexical': True}, {'lexical': 0}, {'lexical': -1}, {'lexical': 1.0},
                    {'lexical': '1'}, {'related': 1, 'lexical': None})]:
            with self.subTest(metadata=metadata):
                rows = [dict(row, **metadata)]
                self.review(rows, '用户报告了损坏。', refs, keep)
                rejected = {}
                checked = intelligence.review(None, raw, rows, rejections=rejected)
                self.assertEqual(bool(checked['items']), keep)
                self.assertEqual(rejected, {} if keep else {'object_binding': 1})

    def test_batch_cautions_distinguish_indirect_and_mixed_hits(self):
        from backend import tools
        def caution(*ranks):
            rows = [dict(id=str(i), ranks=r) for i,r in enumerate(ranks)]
            session = SimpleNamespace(scope=work_memory.Scope.parse({}), rev=1, audit=[], visible={},
                                      lookup_with_step=lambda *_: (rows, 'search'))
            return tools.Reader(session).respond('look_up', dict(query='feedback')).get('caution', '')

        for rank in ('aliasLead', 'glossary'):
            with self.subTest(rank=rank):
                warning = caution({'entity': 1}, {rank: 1})
                self.assertIn('Indirect leads', warning)
                self.assertIn('Glossary and alias leads', warning)
                self.assertIn('complete original body', warning)
        mixed = caution({'lexical': 1, 'related': 1})
        self.assertIn('secondary', mixed)
        self.assertNotIn('background only', mixed)
        self.assertNotIn('navigation only', mixed)
        for malformed in (None, [{}], {'lexical': 0}, *self.unknown):
            with self.subTest(ranks=malformed):
                warning = caution(malformed)
                self.assertIn('Indirect leads', warning)
                self.assertNotIn('secondary', warning)

    def test_only_complete_originals_can_be_quoted_from_weak_leads(self):
        direct = dict(id='a', title='', body='安排返修。', ranks={'lexical': 1})
        ref = dict(id='b', quote=self.report)
        for ranks in self.weak:
            row = dict(id='b', title='设备反馈', body=self.report, ranks=ranks)
            for text in ('The customer filed a formal complaint.', 'The customer never filed a complaint.',
                         '用户报告了损坏。', '由于短路导致损坏。', '昨日收到报告。'):
                with self.subTest(ranks=ranks, text=text):
                    self.review([row], text, [ref], False)
            with self.subTest(ranks=ranks):
                self.review([row], self.report, [ref], True)
                self.review([dict(row, truncated=True)], self.report, [ref], False)
                self.review([row], row['title'], [dict(id='b', quote=row['title'])], False)
                self.review([dict(row, body='')], row['title'], [dict(id='b', quote=row['title'])], True)
                self.review([row], self.report, [dict(id='b', quote='控制板损坏')], False)
                self.review([direct, row], direct['body'], [dict(id='a', quote=direct['body']), ref], False)
                self.review([dict(row, ranks=dict(ranks, lexical=1))], '用户报告了损坏。', [ref], True)

    def test_every_structured_reference_needs_independent_binding(self):
        from unittest.mock import Mock
        a = dict(id='a', p='苔石', day='2026-03-01', title='', body='开始检查。')
        b = dict(a, id='b', day='2026-03-02', body=self.report)
        frame = dict(frame=dict(op='before'), refs=[dict(id=r['id'], quote=r['body']) for r in (a,b)])
        raw = memory_engine.wire(dict(items=[frame]))
        model = Mock()
        for ranks in self.weak:
            for mixed in (False, True):
                with self.subTest(ranks=ranks, mixed=mixed):
                    rejected = {}
                    rows = [a, dict(b, ranks=dict(ranks, lexical=2) if mixed else ranks)]
                    result = intelligence.review(model, raw, rows, rejections=rejected)
                    self.assertEqual(bool(result['items']), mixed)
                    self.assertEqual(result['omitted'], int(not mixed))
                    self.assertEqual(rejected, {} if mixed else {'object_binding': 1})
        model.chat.assert_not_called()

    def test_related_top_three_and_expanded_originals(self):
        import server
        from backend import tools
        from tests import test_refactor
        from tests.test_core import note, stamp
        fx = test_refactor.Refactor()
        self.addCleanup(fx.doCleanups)
        fx.setUp()
        fx.save([dict(note(k), body=self.report) for k in 'abcd'])
        target = [(key, {'related': pos}) for pos, key in enumerate('dcb', 1)]
        for bounds in ({}, dict(validOn='2026-04-08', knownAt=stamp(8))):
            with self.subTest(bounds=bounds):
                scope = work_memory.Scope.parse(dict(project='星桥', **bounds))
                session = work_memory.EvidenceSession(server, scope, fx.state()['rev'])
                reader = tools.Reader(session, question='customer complaint')
                first = reader.respond('look_up', dict(query='customer complaint'))
                self.assertEqual([(r['id'], r['ranks']) for r in first['records'][:3]], target)
                self.assertEqual([session.used[k]['ranks'] for k, _ in target], [r for _, r in target])
                self.assertNotIn('ranks', session.allowed['d'])
                opened = reader.respond('open_record', dict(id='d'))
                self.assertEqual(opened['records'][0]['ranks'], target[0][1])
                self.assertEqual(opened.get('caution'), first['caution'])
                checked = reader.respond('check_evidence', dict(id='d'))
                self.assertEqual(checked.get('caution'), first['caution'])
                self.review(session.sources, 'A complaint was filed.', [dict(id='d', quote=self.report)], False)

    def test_expansion_keeps_the_offered_rank_without_downgrading_a_prior_hit(self):
        import server
        from backend import tools
        from tests import test_refactor
        fx = test_refactor.Refactor()
        self.addCleanup(fx.doCleanups)
        fx.setUp()
        for ranks in self.weak:
            with self.subTest(ranks=ranks):
                session = work_memory.EvidenceSession(server, work_memory.Scope.parse({}), fx.state()['rev'])
                strong = dict(session.visible['n'], ranks={'lexical': 1})
                session.offer([strong], 'direct')
                session.offer([dict(session.visible[key], ranks=ranks) for key in ('n', 'n2')], 'indirect')
                reader = tools.Reader(session)
                direct = reader.respond('open_record', dict(id='n'))
                weak = reader.respond('open_record', dict(id='n2'))
                self.assertEqual(direct['records'][0]['ranks'], strong['ranks'])
                self.assertNotIn('caution', direct)
                self.assertEqual(weak['records'][0]['ranks'], ranks)
                self.assertIn('caution', weak)

    def test_review_timeout_cannot_restore_a_weak_decision(self):
        import json
        import server
        from backend import runtime_agent
        from tests import test_refactor
        from tests.test_core import note
        fx = test_refactor.Refactor()
        self.addCleanup(fx.doCleanups)
        fx.setUp()
        fx.config.update(MODEL_NAME='fixture', MODEL_URL='mock')
        decision = dict(quote=self.report, version=1, state='confirmed')
        fx.save([dict(note(), body=self.report, decisions=[decision])])
        refs = [dict(id='n', quote=self.report)]
        def answer(s, instruction, payload, schemas, invoke):
            invoke('look_up', dict(query='customer complaint'))
            return memory_engine.wire(dict(items=[dict(frame=dict(op='decision'), refs=refs),
                                                  dict(text=self.report, refs=refs)]))
        with patch.object(runtime_agent, 'run_hermes', answer), patch.object(server, 'chat', side_effect=TimeoutError()) as chat:
            result = server.dispatch('/agent', dict(q='customer complaint', project='星桥', use=True))
        self.assertTrue(result['fallback'])
        self.assertEqual(result['items'], [])
        self.assertEqual(result['omitted'], 2)
        self.assertEqual(result['rejections'], {'object_binding': 1, 'timeout': 1})
        self.assertEqual(json.loads(chat.call_args.args[1])['proven'], [])


def replay(query, texts, historical=False, **options):
    rows=[dict(id=str(i),p='A',text=text,day=1,known=1,close=0,links=[])
          for i,text in enumerate(texts)]
    base=dict(p='A',q=query,day=5,known=5,forbid=[],counter=[],split='trial')
    cases=[dict(base,id='positive',gold=['0']),dict(base,id='negative',q='unknown-xz',gold=[])]
    with patch.multiple(bench,rows=rows,cases=cases):
        return bench.repository(historical=historical,**options)['details'][0]


class CrossLanguageLeads(TestCase):
    """Incomplete subject translations can only help the reader find candidates."""

    duration = 'How long must impellers soak?'
    pressure = '黄铜套管需要多大的装配压力？'
    span = '叶轮浸泡时长为52分钟。'
    metric = 'The brass bushing requires an assembly pressure of 26 MPa.'

    def setUp(self):
        from tests import test_refactor
        fx = self.fx = test_refactor.Refactor()
        self.addCleanup(fx.doCleanups)
        fx.setUp()
        fx.config.update(MODEL_NAME='fixture', MODEL_URL='mock')
        base = dict(fx.state()['rows'][0], title='')
        self.fx.save([dict(base,id=k,body=t) for k,t in [
            ('span',self.span), ('metric',self.metric),
            ('fragment','黄铜套管设计已批准。'), ('rate','每隔三分钟一次。'),
            ('unrelated','Assembly temperature is 36 °C.'),
            ('separate','Measure the pressure. Assembly requires 22 bolts.'),
            ('long','x'*1700+' lasting 3 hours.'),
            ('other','无人值守。')]] + [dict(base,id='away',p='海风',body=self.span)])

    def reader(self, question, scope=None, external=False):
        from backend import tools
        import server
        scope = dict(project='星桥') if scope is None else scope
        session = work_memory.EvidenceSession(server, work_memory.Scope.parse(scope), self.fx.state()['rev'])
        if external:
            session.external=dict(id='external:sag')
        return tools.Reader(session, question=question)

    def test_recurrence_in_another_language_is_only_a_hint(self):
        q = 'How often is the compost bin turned?'
        reader = self.reader(q)
        page = reader.respond('look_up',dict(query=q))
        ranks = {r['id']:r['ranks'] for r in page['records']}
        self.assertIn('rate',ranks)
        self.assertEqual(set(ranks['rate']),{'answerType'})
        self.assertNotIn('rate',reader.session.query_confirmed)
        self.assertNotIn('span',ranks)
        for other in (self.reader(q,{}),self.reader(q,external=True)):
            self.assertFalse(any('answerType' in r['ranks']
                                 for r in other.respond('look_up',dict(query=q))['records']))

    def test_sparse_original_finds_values_as_hints_only(self):
        for clock in ({},dict(validOn='2026-04-08')):
            for question,key,rewrite in [(self.duration,'span','叶轮浸泡'),(self.pressure,'metric','bushing')]:
                with self.subTest(question=question,clock=clock):
                    reader = self.reader(question,dict(project='星桥',**clock))
                    session = reader.session
                    page = reader.respond('look_up',dict(query=question))
                    ids = [r['id'] for r in page['records']]
                    self.assertEqual(ids, (['fragment'] if key=='metric' else [])+[key])
                    self.assertIn('answer type',page['caution'])
                    for result in (page, reader.respond('open_record',dict(id=key)),
                                   reader.respond('check_evidence',dict(id=key)),
                                   reader.respond('look_up',dict(query=rewrite))):
                        row = next(r for r in result['records'] if r['id']==key)
                        self.assertEqual(row['ranks'],dict(answerType=1))
                        self.assertNotIn('citation',row)
                    self.assertIn(key,session.query_candidates)
                    self.assertNotIn(key,session.query_confirmed)
                    if key=='metric':
                        self.assertIn('fragment',session.query_confirmed)
                        self.assertIn('lexical',session.used['fragment']['ranks'])

    def test_value_hints_are_scoped_to_the_original_question(self):
        def ids(reader):
            return [r['id'] for r in reader.respond('look_up',dict(query=self.duration))['records']]
        self.assertFalse(ids(self.reader(self.duration,{})))
        self.assertFalse(ids(self.reader('How long is a tour?')))
        self.assertFalse(ids(self.reader(self.duration,external=True)))
        self.fx.config['LOCAL_TERMS']=False
        self.assertFalse(ids(self.reader(self.duration)))

    def test_embedding_and_registered_terms_keep_their_existing_ranks(self):
        self.fx.config.update(EMBED_URL='fixture', EMBED_NAME='fixture')
        def vectors(texts,opt,*,purpose='passage'):
            return [[1.,0.] if t == self.duration or self.span in t else [0.,1.] for t in texts]
        reader = self.reader(self.duration)
        reader.semantic = True
        with patch.object(memory_engine,'embed',side_effect=vectors):
            page = reader.respond('look_up',dict(query=self.duration))
        row, = page['records']
        self.assertEqual((row['id'],row['ranks']),('span',{'vector':1}))
        self.assertNotIn('span',reader.session.query_confirmed)
        reader = self.reader('pressure')
        page = reader.respond('look_up',dict(query='pressure'))
        self.assertTrue(any('terminology' in r['ranks'] for r in page['records']))
        self.assertIn('metric',reader.session.query_confirmed)

    def test_value_hints_do_not_unlock_exploration_or_displace_direct_hits(self):
        rows=self.fx.state()['rows']
        base=next(r for r in rows if r['id']=='span')
        direct=[dict(base,id='hit%d'%i,body='Impellers are ready.') for i in range(6)]
        for count in (5,6):
            self.fx.save(rows + direct[:count])
            reader=self.reader(self.duration)
            page=reader.respond('look_up',dict(query=self.duration))
            self.assertEqual(len(page['records']),6)
            self.assertEqual('span' in [r['id'] for r in page['records']],count==5)
            self.assertEqual(reader.session.query_confirmed,{d['id'] for d in direct[:count]})
            self.assertEqual(page.get('searchReceipt',{}).get('canExplore',False),count==6)
            if count==5:
                denied=reader.respond('look_up_more',dict(query='impeller'))
                self.assertEqual(denied['status'],'invalid')

    def test_reviewer_and_interruption_cannot_promote_a_value_hint(self):
        from backend import runtime_agent
        import server
        vote=dict(verdicts=[dict(index=0,verdict='supported')], coverage=[dict(part=self.duration,indices=[0])])
        for interrupted in (False,True):
            observed=[]
            def answer(s, instruction, payload, schemas, invoke):
                records=invoke('look_up',dict(query=self.duration))
                observed.extend(r['id'] for r in records)
                if interrupted:
                    raise runtime_agent.ReaderInterrupted('stopped')
                return memory_engine.wire(dict(items=[dict(text=self.span,refs=[dict(id='span',line=1)])]))
            with self.subTest(interrupted=interrupted), patch.object(runtime_agent,'run_hermes',answer), \
                    patch.object(server,'chat',return_value=memory_engine.wire(vote)):
                result=server.dispatch('/agent',dict(q=self.duration,rev=self.fx.state()['rev'],project='星桥',use=True))
                self.assertEqual(result['items'],[])
                self.assertEqual(observed,['span'])
                self.assertEqual(result['fallback'], interrupted)
                if interrupted:
                    self.assertFalse(any('candidateSelection' in c for c in result['candidates']))
                else:
                    card=next(r for r in result['candidates'] if r['id']=='span')
                    self.assertNotIn('candidateSelection',card)
                    self.assertIn('query_provenance',card['issues'])


class Retrieval(TestCase):
    def test_frozen_baseline(self):
        """Freeze the old questions, gold, graph and simulated vocabulary. Score both channels."""
        self.assertEqual(bench.compare()['sha256'],'b3ca10462876f9232f29a1806b4517d97d6f9aa684055f8b6f8f7d8df6d947ed')
        missing={'X02','X09','L03','L09','L10','Y06'}
        for history in (False,True):
            old=bench.repository(historical=history,local_terms=False)['details']
            self.assertEqual({x['id'] for x in old if x['score'] and x['score']['recall']<1},missing)
            self.assertEqual({x['id'] for x in old if x['contextOnlyGold']},{'L03','Y06'})
            self.assertTrue(all(x['eligibleGold'] for x in old if x['id'] in missing))
            self.assertTrue(all(not x['sharedTerms'] for x in old if x['id'] in missing))
            actual=bench.repository(historical=history)['details']
            self.assertTrue(all(not x['leaks'] and not x['contextLeaks'] for x in actual))
            for control,new in zip(old,actual):
                if new['id'] in missing:
                    self.assertEqual(new['score']['recall'],1,new)
                    self.assertIn('related' if new['id']=='L09' else 'terminology',new['ranks'][0])
                else:
                    self.assertEqual(control['pred'],new['pred'],new['id'])

    def test_concepts(self):
        """Out-of-suite combinations, reverse translation, distractors and English boundaries."""
        for historical in (True,False):
            for query,hit,distractors in [
              ('pneumatic valve','气动阀泄漏',['气动泵异常','球阀故障','pneumatics valveless']),
              ('传感器校准','Sensor calibration delayed',['Sensor order','valve calibration']),
              ('电压漂移','VOLTAGE drift exceeded tolerance',['alignment drift','voltage issue']),
              ('付款日期','payment date pending',['shipment date','payment failed']),
              ('液压阀','HYDRAULIC-VALVE leaking',['hydraulic pump','pneumatic valve']),
              ('交货日期','需要核对交期',['检验日期','交货人']),
              ('物料短缺','material shortage resolved',['material costs','staff shortage'])]:
                with self.subTest(query=query,historical=historical):
                    value=replay(query,[hit,*distractors],historical)
                    self.assertEqual(value['pred'][0:1],['0'])
                    self.assertEqual([x for x in value['ranks'] if 'terminology' in x],[value['ranks'][0]])

    def test_no_broadening(self):
        """Do not drop a modifier, assemble a hit across sentences, or split English words."""
        with patch.object(memory_engine,'has_fts',return_value=False):
            for q,items in [('hydraulic pump',['液压阀。气动泵','液压阀','pumping unit']),
                            ('ceramic pump',['液压泵故障']),
                            ('客户投诉',['客户点赞','客户反馈建议','员工反馈质量问题']),
                            ('对准漂移',['misalignment drifting']),
                            ('vacuum valve',['真空系统维护。清洗气动阀'])]:
                for historical in (True,False):
                    self.assertEqual(replay(q,items,historical)['pred'],[],q)

    def test_topic_not_equivalence(self):
        """A complaint is stronger than a report of a defect. Prefer literal evidence."""
        for historical in (True,False):
            weak=replay('客户投诉',['客户反映产品故障','客户点赞'],historical)
            self.assertEqual(weak['pred'],['0'])
            self.assertIn('related',weak['ranks'][0])
            direct=replay('客户投诉',['已收到客户投诉','客户反映产品故障'],historical)
            self.assertEqual(direct['pred'][0],'0')
            self.assertNotIn('related',direct['ranks'][0])

    def test_alias_boundary(self):
        """An English abbreviation is a token, not a substring of another word."""
        row=lambda i,text:dict(id=i,title=text,body='',p='P',day='2026-04-12')
        alias=dict(predicate='alias',status='Confirmed',subject='IT',object='信息部',project='P')
        with patch.object(work_memory.facts,'timeline',return_value=[alias]):
            self.assertFalse(work_memory.alias_matches([],{'a':row('a','信息部')},'audit',''))
            self.assertFalse(work_memory.alias_matches([],{'a':row('a','audit')},'信息部',''))
            self.assertEqual(work_memory.alias_matches([],{'a':row('a','信息部')},'IT部门',''),['a'])

    def test_quality_classification(self):
        """Track weak leads, strict gold and supplemental context separately."""
        result=bench.repository()
        items={x['id']:x for x in result['details']}
        self.assertEqual(items['L09']['relevance'],'related_only')
        self.assertEqual(items['X02']['relevance'],'risk_only')
        self.assertEqual(items['X09']['relevance'],'topic_only')
        self.assertEqual(items['L13']['counter'],['Lg'])
        self.assertEqual(sum(m['positive'] for m in result['metrics']),25)
        self.assertEqual(sum(m['related_only'] for m in result['metrics']),1)
        self.assertEqual(sum(m['false_hits'] for m in result['metrics']),0)

    def test_unwarranted_claims(self):
        """Even a positive reviewer vote cannot convert a lead or risk into an event."""
        server=SimpleNamespace(chat=lambda *_:'{"verdicts":[{"index":0,"verdict":"supported"}]}')
        for quote,text,ok in [
            ('有断电风险','已经发生供电中断',False),
            ('机房停电风险','机房已停电',False),
            ('停电风险很高','机房可能发生停电',True),
            ('已发生断电','发生了停电',True),
            ('客户反馈缺陷','用户已正式投诉',False),
            ('客户反馈缺陷','没有任何投诉',False),
            ('客户反馈缺陷','无法确定是否有投诉',True),
            ('用户反映漏液，已登记投诉','已收到投诉',True),
            ('催办交货日期','交期已确定',False),
            ('交货日期尚未确定','交期已经确认',False),
            ('催办交货日期','交期还需跟进',True),
            ('交期已确定','交期已确定',True)]:
            with self.subTest(text=text):
                item=dict(text=text,refs=[dict(id='r',quote=quote)])
                result=intelligence.adjudicate(server,dict(items=[item],omitted=0),[dict(id='r',body=quote)],{},None)
                self.assertEqual(bool(result['items']),ok)

    def test_qualified_facts(self):
        """Keep tense and uncertainty. A scope restriction is stronger than a synonym."""
        for query,report in [('budget freeze','The budget is frozen.'),
                             ('预算冻结','预算已冻结'),('电压漂移','电压出现漂移'),
                             ('motor failure','motor has failed'),('customer complaint','客户已投诉')]:
            for h in (True,False):
                with self.subTest(q=query,h=h):
                    self.assertEqual(replay(query,[report],h)['pred'],['0'])

    def test_no_synthetic_proof(self):
        """Pressure sensor matches by terminology, but only the visible source can be quoted."""
        from tests import test_refactor
        from backend import tools
        import server
        fx=test_refactor.Refactor()
        self.addCleanup(fx.doCleanups)
        fx.setUp()
        rows=fx.state()['rows']
        rows[0]['body']='压力传感器需返修。'
        rows[1]['body']='客户反映产品故障。'
        rows[2]['body']='压力传感器已到货。'
        fx.save(rows)
        with patch.object(memory_engine,'embed',side_effect=AssertionError('no encoder')):
            for scope in (dict(project='星桥'),dict(project='星桥',validOn='2026-04-08')):
                session=work_memory.EvidenceSession(server,work_memory.Scope.parse(scope),fx.state()['rev'])
                reader=tools.Reader(session)
                hit,=reader.respond('look_up',dict(query='pressure sensor'))['records']
                self.assertEqual(hit['id'],'n')
                self.assertEqual(hit['body'],rows[0]['body'])
                self.assertNotIn('pressure sensor',str(session.sources))
                self.assertEqual(hit['citation'],dict(id='n',line=1))
                self.assertIn('caution',reader.respond('look_up',dict(query='用户投诉')))
            self.assertFalse(fx.read('memory.search',dict(query='pressure sensor'),ids=['n2']))
        fx.config['LOCAL_TERMS']=False
        self.assertFalse(fx.read('memory.search',dict(query='pressure sensor')))

    def test_modifiers_without_cross_object_matching(self):
        """Allow an intervening modifier only within one object, clause and authorized excerpt."""
        checks=[('预算冻结','预算暂时被冻结'),('motor failure','motor suddenly failed'),
                ('hydraulic pump','the hydraulic replacement pump'),('气动阀','气动比例阀泄漏'),
                ('budget freeze','The department budget was temporarily frozen.')]
        for q,text in checks:
            for h in (True,False):
                with self.subTest(query=q,h=h):
                    self.assertEqual(replay(q,[text],h)['pred'],['0'])
        for q,rows in [('hydraulic pump',['液压阀和气动泵','hydraulic valve and pneumatic pump','液压[excluded]泵']),
                       ('用户投诉',['客户报告无异常','客户反馈未发现故障','客户反映已排除缺陷','客户反馈正常']),
                       ('用户投诉',['客户反馈。之后另一个项目出现故障'])]:
            for h in (True,False):
                with self.subTest(query=q,h=h):
                    self.assertEqual(replay(q,rows,h)['pred'],[])

    def test_evidence_strength(self):
        """Do not erase a later observation or upgrade a denial into an event."""
        for text,quotes,reject in [
            ('已发生停电',['机房存在停电风险','次日已发生停电，仍有复发风险'],False),
            ('机房未停电',['机房停电风险'],True),
            ('用户投诉了产品',['客户反馈缺陷，未投诉'],True),
            ('未投诉',['客户反馈了缺陷，未投诉'],False),
            ('交期已确定',['需要催办交期','交期已确定，无需催办'],False),
            ('交期为周五',['已催办交货日期'],True),
            ('交期已确认',['交期未确认'],True)]:
            with self.subTest(text=text):
                self.assertEqual(intelligence.unsupported_outcome(dict(
                    text=text,refs=[dict(quote=q) for q in quotes])),reject)

    def test_channel_controls(self):
        """A lexical control never gets terminology recall. Report extra hits on positives."""
        from scripts import audit_evaluation
        report=bench.offline_controls()
        for old,new in [('lexical','current'),('snapshot_lexical','snapshot')]:
            misses=lambda k:{r['id'] for r in report[k]['details'] if r['score'] and not r['score']['recall']}
            self.assertEqual(len(misses(old)),6)
            self.assertEqual(misses(new),set())
            self.assertEqual(sum(m['extra_hits'] for m in report[new]['metrics']),5)
        for result in list(audit_evaluation.retrieval())[:2]:
            self.assertEqual(result['counterevidence'],{'L13':['Lg']})
            self.assertNotIn('L13',result['misses'])

    def test_direct_beats_weak(self):
        """The lexical fragment in an indirect lead must not outrank the full translated term."""
        for h in (True,False):
            self.assertEqual(replay('用户投诉',['customer complaint','用户反馈设备故障'],h)['pred'],['0','1'])

    def test_source_strength_and_negation(self):
        """Keep the qualifier when it occurs in the source but not in the quoted assertion."""
        for text,quote,blocked in [
            ('机房停电','机房停电风险高',True),('机房有停电风险','机房停电风险高',False),
            ('客户投诉','客户反馈缺陷，未发现客户投诉',True),('客户反馈缺陷','客户反馈缺陷',False),
            ('交期已明确','无法确认交期已明确',True)]:
            with self.subTest(quote=quote):
                self.assertEqual(intelligence.unsupported_outcome(dict(
                    text=text,refs=[dict(quote=quote)])),blocked)

    def test_quote_cannot_cut_off_risk(self):
        """A literal citation prefix is valid text, yet cannot erase the rest of the visible clause."""
        model=SimpleNamespace(chat=lambda *_:'{"verdicts":[{"index":0,"verdict":"supported"}]}')
        for quote,body in [('机房停电','机房停电风险持续上升。'),('交期已确定','尚不能确认交期已确定。'),
                           ('客户投诉','客户反馈缺陷，未收到客户投诉。')]:
            with self.subTest(quote=quote):
                item=dict(text=quote,refs=[dict(id='r',quote=quote)])
                result=intelligence.adjudicate(model,dict(items=[item],omitted=0),[dict(id='r',body=body)],{},None)
                self.assertFalse(result['items'])

    def test_review_snapshot_is_derived(self):
        """R3-09 derives its status from both runs. Missing or forbidden sources cannot pass."""
        from scripts.v2_cases import retrieval_status
        reports=[bench.repository(historical=h) for h in (False,True)]
        self.assertIn('额外',retrieval_status(reports))
        reports[1]['details'][0]['score']['recall']=0
        self.assertIn('漏召',retrieval_status(reports))
        reports[0]['details'][0]['contextLeaks']=['foreign']
        self.assertIn('越界',retrieval_status(reports))
        self.assertIn('未完成',retrieval_status(reports[:1]))

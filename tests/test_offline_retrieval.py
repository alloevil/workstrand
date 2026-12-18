"""D06. Frozen retrieval regression, contrastive controls and evidence checks. No network."""
from unittest import TestCase
from unittest.mock import patch
from types import SimpleNamespace

from backend import intelligence, memory_engine, work_memory
from tests import retrieval_eval as bench


def replay(query, texts, historical=False, **options):
    rows=[dict(id=str(i),p='A',text=text,day=1,known=1,close=0,links=[])
          for i,text in enumerate(texts)]
    base=dict(p='A',q=query,day=5,known=5,forbid=[],counter=[],split='trial')
    cases=[dict(base,id='positive',gold=['0']),dict(base,id='negative',q='unknown-xz',gold=[])]
    with patch.multiple(bench,rows=rows,cases=cases):
        return bench.repository(historical=historical,**options)['details'][0]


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

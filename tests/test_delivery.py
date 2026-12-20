"""A01–A08: real SQLite reads, scripted Hermes boundaries. No external data."""
import json
import unittest
from unittest.mock import patch
import server as s
from backend import intelligence as intel, fusion, runtime_agent
from tests import test_hermes_only as fixtures


class Delivery(unittest.TestCase):

    def setUp(self):
        fixtures.HermesOnly.setUp(self)
        self.other = dict(self.source,id='c',day='2025-01-02',body='我明早补录编号。')
        s.update(dict(rev=1,rows=[self.source,self.other]))
        self.free = dict(text='明早补录编号',refs=[dict(id='c',line=1)])
        self.frame = dict(frame=dict(op='before'),refs=[dict(id=r['id'],quote=r['body']) for r in (self.source,self.other)])

    def ask(self,items,reply=None,read=True,**fields):
        def answer(server,instruction,message,schemas,invoke):
            if read:
                for key in ('a','c'):
                    invoke('open_record',dict(id=key))
            return json.dumps(dict(items=items,**fields))
        with patch.object(runtime_agent,'run_hermes',answer),patch.object(s,'chat',side_effect=reply):
            # Answer-turn expansion requires prior selection. Keep abstentions unread.
            selection = dict(ids=['a','c']) if read else {}
            return s.dispatch('/agent',dict(self.question,rev=2,q='我做什么，为什么？',**selection))

    def test_mixed_review_failure(self):
        for failure in (TimeoutError(),lambda *_:'{"verdicts":[]}'):
            result=self.ask([self.free,self.frame],failure)
            self.assertEqual(len(result['items']),1)
            self.assertIn('proof',result['items'][0])
            self.assertEqual(result['delivery'],'partial')
            self.assertEqual(result['omitted'],1)

    def test_abstention_requires_read(self):
        for read,expected in [(True,'insufficient'),(False,'unread')]:
            self.assertEqual(self.ask([],read=read,abstain=True)['delivery'],expected)
        self.assertEqual(self.ask([])['delivery'],'empty')
        self.assertEqual(self.ask([self.free],TimeoutError())['delivery'],'unavailable')

    def test_timeout_configuration_bounds(self):
        from types import SimpleNamespace
        for value, seconds in [('invalid',95),('1',5),(900,300)]:
            with self.subTest(value=value):
                server=SimpleNamespace(opt=lambda _:value)
                self.assertEqual(runtime_agent.remaining(server),seconds)

    def test_deadline_shared(self):
        with patch('time.monotonic',return_value=10) as now:
            with runtime_agent.answer_budget(s):
                now.return_value=100
                self.assertLessEqual(runtime_agent.remaining(s),5)
                now.return_value=106
                with self.assertRaises(TimeoutError):
                    runtime_agent.remaining(s)

    def test_missing_part_and_question(self):
        packets=[]
        def review(_,raw):
            packets.append(json.loads(raw))
            return json.dumps(dict(verdicts=[dict(index=0,verdict='supported')],
                coverage=[dict(part='我做什么',indices=[0]),dict(part='为什么',indices=[])]))
        result=self.ask([self.free],review)
        self.assertEqual(packets[0]['question'],'我做什么，为什么？')
        self.assertEqual(result['missing'],['为什么'])
        self.assertEqual(result['delivery'],'partial')
        self.assertEqual(len(result['items']),1)

    def test_coverage_cannot_resurrect_rejected_claim(self):
        self.assertEqual(intel.coverage('何时',[dict(part='何时',indices=[0])],
                         {0:'insufficient'})['missing'],['何时'])
        for part,ids in [('伪造',[0]),('何时',[False]),('何时',[3])]:
            self.assertEqual(intel.coverage('何时',[dict(part=part,indices=ids)],
                             {0:'supported'}),dict(coverage='unknown'))

    def test_small_project_read_context(self):
        from backend import tools, work_memory
        for name,args in [('look_up',dict(query='unmatched')),('timeline_query',{}),('tasks',{})]:
            session=work_memory.EvidenceSession(s,work_memory.Scope.parse(self.question),2)
            reader=tools.Reader(session)
            packet=reader.respond(name,args)
            seen=packet['records']+packet.get('contextRecords',[])
            self.assertEqual({r['id'] for r in seen},{'a','c'})
            self.assertNotIn('私人记录',str(packet))
            self.assertEqual(reader.remaining,1)
            self.assertFalse(reader.respond(name,args).get('contextRecords'))
            self.assertFalse(reader.respond(name,args).get('contextRecords'))

    def test_no_ambient_scope_expansion(self):
        from backend import tools, work_memory
        for d,name,args in [({},'look_up',dict(query='unmatched')),
                            (self.question,'open_record',dict(id='a')),
                            (self.question,'look_up',dict(invalid=True))]:
            session=work_memory.EvidenceSession(s,work_memory.Scope.parse(d),2)
            packet=tools.Reader(session).respond(name,args)
            self.assertNotIn('contextRecords',packet)

    def test_actor_swap(self):
        wrong=dict(self.free,text='测试承诺明早补录编号')
        result=self.ask([wrong],lambda *_:'{"verdicts":[{"index":0,"verdict":"supported"}]}')
        self.assertEqual(result['items'],[])


class Fusion(unittest.TestCase):
    def pair(self,a,b,origins=None):
        rows=[dict(id=str(i),p='P',body=t,day='2025-01-01') for i,t in enumerate([a,b])]
        items=[dict(text=r['body'],refs=[dict(id=r['id'],quote=r['body'])]) for r in rows]
        with patch.object(s,'chat',return_value='{"groups":[{"kind":"equivalent","ids":[0,1]}]}'):
            return fusion.reconcile(s,items,origins or [{1},{1}],rows,False)[0]

    def test_topic_pipeline_and_opt_out(self):
        rows=[dict(id=str(i),p='P',day='2025-01-01',body=v,title='') for i,v in enumerate(
            ['复检已通过，可以出库','复检合格，准许出库'])]
        items=[dict(text=r['body'],refs=[dict(id=r['id'],quote=r['body'])]) for r in rows]
        for enabled in [True,False]:
            with patch.object(intel,'generate',return_value='{}'),patch.object(
                    intel,'review',return_value=dict(items=items,omitted=0)),patch.object(
                    s,'opt',{'SEMANTIC_FUSION':enabled}.get),patch.object(
                    s,'chat',return_value='{"groups":[{"kind":"equivalent","ids":[0,1]}]}') as chat:
                out=intel.summarize(s,rows,'knowledge','交接','zh')
                self.assertEqual(out['batches'],1)
                self.assertEqual(len(out['items']),1 if enabled else 2)
                self.assertEqual(chat.call_count,int(enabled))

    def test_wiki_empty_coverage_compatibility(self):
        from types import SimpleNamespace
        row=dict(id='n',p='P',body='已入库')
        claim=dict(text='已入库',refs=[dict(id='n',quote='已入库')])
        answer=dict(items=[claim],omitted=0)
        good=dict(index=0,verdict='supported')
        def review(votes,**extra):
            server=SimpleNamespace(chat=lambda *_:json.dumps(dict(verdicts=votes,**extra)))
            return intel.adjudicate(server,answer,[row],{},None)
        self.assertEqual(review([good],coverage=[]),answer)
        for votes,extra in [([],{}),([good,good],{}),([good],dict(coverage=['injected'])),
                            ([good],dict(unknown=[])),([good],dict(coverage=None))]:
            with self.assertRaises(intel.ReviewFormatError):
                review(votes,**extra)

    def test_batch_independence(self):
        for origins in [[{1},{1}],[{1},{2}]]:
            out=self.pair('蓝箱通过复检，准予放行','蓝箱复查合格，可以发走',origins)
            self.assertEqual(len(out),1)
            self.assertEqual(len(out[0]['refs']),2)

    def test_reject_false_equivalence(self):
        for a,b in [('蓝箱放行','灰箱放行'),('交付3台','交付4台'),('验收通过','验收未通过'),
                    ('收到第一批','收到第二批'),('收到文件','再次收到文件'),('样机可发','样机已发')]:
            with self.subTest(a=a):
                self.assertEqual(len(self.pair(a,b,[{1},{2}])),2)

    def test_repeat_inside_claim(self):
        row=dict(id='a',p='P',body='补丁已收')
        item=dict(text='补丁已收；补丁已收。',refs=[dict(id='a',quote=row['body'])])
        out=fusion.collapse_related([item],{'a':row})
        self.assertEqual(out[0]['text'].count('补丁已收'),1)
        self.assertEqual(out[0]['variants'][0],item)

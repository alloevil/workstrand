import json,unittest,threading,tempfile,os,sys
from tests.review_fixture import scripted, supported
from pathlib import Path
from unittest.mock import patch
from http.server import BaseHTTPRequestHandler,HTTPServer
import server as s
from tests.review_fixture import reader
from backend import intelligence as intel
from backend import memory_engine as mem

def entry(i,**kwargs):
    return dict(id='n'+str(i),p='FAQ',day='2026-12-03',title='文章内容评审',body='决定先试常见问题页。',**kwargs)

class TestUpgrade(unittest.TestCase):
    def setUp(self):
        root=tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.settings={}
        for ctx in (patch.object(s,'DATA',Path(root.name)),patch.object(s,'AUTO',False),
                    patch.object(s,'opt',side_effect=lambda k,default='':self.settings.get(k,default))):
            ctx.start()
            self.addCleanup(ctx.stop)
        s.setup()
    def test_legacy_bad_date_is_scoped_to_existing_record(self):
        bad={**entry(1),'day':'2026-02-30'}
        with s.db() as db:
            db.execute("INSERT INTO notes VALUES('n1',0,?,'legacy','idle',NULL)", (json.dumps(bad),))
            db.execute('UPDATE app SET rev=1')
        s.setup()
        fresh=entry(2)
        state=s.update(dict(rev=1,rows=[fresh,bad]))
        self.assertEqual(state['rows'],[fresh,bad])
        for invalid in [dict(bad,day='2026-02-31'),dict(bad,id='n3'),
                        dict(bad,reminders=[dict(until='2026-02-30')])]:
            with self.assertRaises(ValueError):
                s.update(dict(rev=2,rows=[fresh,invalid]))
        fixed=dict(bad,day='2026-02-28',versions=[dict(title=bad['title'],legacyDay=bad['day'])])
        self.assertEqual(s.update(dict(rev=2,rows=[fresh,fixed]))['rows'],[fresh,fixed])
        with self.assertRaises(ValueError):
            s.update(dict(rev=3,rows=[fresh,bad]))
        with s.db() as db:
            self.assertEqual(s.state(db)['rev'],3)

    @patch('backend.runtime_agent.run_hermes', reader)
    def test_support_and_reports(self):
        from datetime import date
        self.settings.update(AUTO_DIGEST=True,MODEL_NAME='test',MODEL_URL='mock')
        support=entry(2)
        reference={**support,'version':1}
        x=entry(1,decisions=[dict(quote='决定先试常见问题页',version=1,state='confirmed',support=reference)])
        x['day']=date.today().isoformat()
        self.assertEqual(mem.states(x,{'n2':support})['决定先试常见问题页'],'confirmed')
        self.assertEqual(mem.states(x,{'n2':{**support,'body':'changed'}})['决定先试常见问题页'],'stale')
        self.assertNotIn('常见问题页',mem.record(x,{})['body'])
        s.update(dict(rows=[x,support],rev=0))
        result={'items':[dict(text='current',refs=[dict(id='n1',quote='常见问题页')])]}
        with patch.object(s,'chat',side_effect=scripted(lambda *_:mem.wire(result))) as call:
            intel.run_digest(s)
            intel.run_digest(s)
            self.assertEqual(call.call_count,2)
            self.assertTrue(s.dispatch('/reports',{})['reports'][0]['current'])
            s.update(dict(rows=[x],rev=1))
            self.assertFalse(s.dispatch('/reports',{})['reports'][0]['current'])
    def test_journal_concurrent_commit(self):
        first, second = entry(1), entry(2)
        s.update(dict(rows=[first], rev=0))
        with s.db() as reader:
            # WAL permits a real writer to commit between the two reads.
            self.assertEqual(reader.execute('PRAGMA journal_mode=WAL').fetchone()[0], 'wal')
            commits = []
            def interleave(sql):
                if 'SELECT id,raw FROM notes' in sql:
                    commits.append(s.update(dict(rows=[second], rev=1)))
            reader.set_trace_callback(interleave)
            view = mem.snapshot(reader)
            reader.set_trace_callback(None)
            self.assertEqual([x['rev'] for x in commits], [2])
            self.assertTrue(view['ok'])
            self.assertEqual(view['rows'], [mem.canonical(first)])
            self.assertFalse(reader.in_transaction)
            latest = mem.snapshot(reader)
            self.assertTrue(latest['ok'])
            self.assertEqual(latest['rows'], [mem.canonical(second)])

    def test_journal_borrowed_transaction(self):
        s.update(dict(rows=[entry(1)], rev=0))
        with s.db() as c:
            c.execute("UPDATE journal SET hash='broken'")
            with self.assertRaises(ValueError):
                mem.snapshot(c, 'invalid')
            self.assertTrue(c.in_transaction)
            self.assertFalse(mem.snapshot(c)['ok'])
            c.rollback()
            self.assertTrue(mem.snapshot(c)['ok'])
            self.assertFalse(c.in_transaction)

    def test_journal(self):
        s.update(dict(rows=[entry(1)],rev=0))
        with s.db() as c:
            t=mem.snapshot(c)['first']
        s.update(dict(rows=[{**entry(1),'title':'变更'}],rev=1))
        s.update(dict(rows=[],rev=2))
        with s.db() as c:
            snap=mem.snapshot(c,t)
            self.assertTrue(snap['ok'])
            self.assertEqual(snap['rows'][0]['title'],'文章内容评审')
            self.assertEqual(snap['trash'],[])
            self.assertEqual(mem.snapshot(c)['trash'][0]['note']['title'],'变更')
            c.execute("UPDATE journal SET hash='broken' WHERE seq=2")
            self.assertFalse(mem.snapshot(c)['ok'])
    def test_revocation(self):
        from tests.review_fixture import reader
        worker=patch('backend.runtime_agent.run_hermes',reader)
        worker.start()
        self.addCleanup(worker.stop)
        x=entry(1,decisions=[dict(version=1,state='withdrawn',quote='决定先试常见问题页')])
        s.update(dict(rows=[x,entry(2,demo=True)],rev=0))
        self.settings.update(MODEL_URL='mock',MODEL_NAME='test')
        with patch.object(s,'chat',return_value='{"items":[]}') as chat:
            d=dict(q='文章',rev=1,use=True,txt='决定先试常见问题页')
            self.assertNotIn('决定先试常见问题页',mem.wire(s.dispatch('/agent',d)))
            s.dispatch('/ask',d)
            s.dispatch('/synthesis',dict(mode='topic',rev=1,ids=['n1']))
            self.assertEqual(chat.call_count,3)
            for call in chat.call_args_list:
                self.assertNotIn('决定先试常见问题页',call.args[1])
                self.assertNotIn('n2',call.args[1])
    def test_check_references_then_review(self):
        source = dict(id='e1', title='Test', body='A: 3 items, not 5.', _bindings={'secret': 'private'})
        refs = [dict(id='e1', quote='3 items')]
        one = dict(text='A has three items', refs=refs)
        two = dict(text='A has five items', refs=refs)
        three = dict(text='B is done', refs=refs)
        raw = mem.wire(dict(items=[one, two, three, dict(text='extra', refs=[dict(id='e1', quote='fake')])]))
        votes = [dict(index=2, verdict='insufficient'), dict(index=0, verdict='supported'),
                 dict(index=1, verdict='contradicted')]
        self.assertEqual(len(intel.verify(raw, [source])['items']), 3)
        with patch.object(s, 'chat', return_value=mem.wire(dict(verdicts=votes))) as chat:
            self.assertEqual(intel.review(s, raw, [source]), dict(items=[one], omitted=3))
            instruction, payload = chat.call_args.args
            self.assertEqual(instruction, intel.REVIEW)
            self.assertNotIn('private', payload)
            self.assertNotIn('fake', payload)
            self.assertEqual([v['index'] for v in json.loads(payload)['claims']], [0, 1, 2])
            for bad in [None, [], votes[:-1], votes+[votes[0]], votes[:2]+[votes[0]],
                        votes[:2]+[{}], votes[:2]+[dict(votes[-1], text='rewrite')]] + [
                            votes[:2]+[dict(votes[-1], **change)] for change in (
                                dict(index=True), dict(index=-1), dict(index=3), dict(verdict='maybe'))]:
                chat.return_value = mem.wire(dict(verdicts=bad))
                with self.assertRaises(ValueError):
                    intel.review(s, raw, [source])
            for chat.return_value in ['{}', '[]', '{"verdicts":[],"verdicts":[]}', 'not JSON']:
                with self.assertRaises(ValueError):
                    intel.review(s, raw, [source])
            chat.reset_mock()
            with self.assertRaises(ValueError):
                intel.review(s, raw, [dict(source, title='x'*49000)])
            with self.assertRaises(ValueError):
                intel.review(s, '{"items":[],"items":[]}', [source])
            intel.review(s, '{"items":[]}', [source])
            chat.assert_not_called()
        with patch.object(s, 'chat', side_effect=TimeoutError()), self.assertRaises(TimeoutError):
            intel.review(s, raw, [source])

    def test_agent_preview_withholds_tail_metadata(self):
        text = '决定只做内部评审'
        row = dict(entry(1), body='x'*1600+'。'+text, closed=[text],
                   decisions=[dict(version=1, state='confirmed', quote=text)])
        s.update(dict(rows=[row], rev=0))
        self.settings.update(MODEL_URL='mock', MODEL_NAME='test')
        answer = mem.wire(dict(items=[dict(text='评审',refs=[dict(id='n1',quote='评审')])]))
        from tests.review_fixture import reader
        with patch('backend.runtime_agent.run_hermes',reader),patch.object(s, 'chat', side_effect=[answer, TimeoutError()]) as chat:
            result = intel.agent(s,dict(q='文章', project='FAQ', use=True))
            self.assertEqual(result['items'], [])
            self.assertEqual(chat.call_count, 2)
            for request in chat.call_args_list:
                self.assertNotIn(text, request.args[1])
            self.assertNotIn(text, mem.wire(result))

    @patch('backend.runtime_agent.run_hermes', reader)
    def test_fusion(self):
        rows=[mem.record(entry(i)) for i in range(41)]
        def response(instruction,payload):
            data=json.loads(payload)
            if isinstance(data,list):
                return mem.wire(dict(groups=[dict(kind='equivalent',ids=[0,2]),dict(kind='conflict',ids=[1,3])]))
            k=data['records'][0]['id']
            texts=['常见问题页试点','状态甲'] if k=='n0' else ['试验常见问题页','状态乙']
            return mem.wire(dict(items=[dict(text=t,refs=[dict(id=k,quote='常见问题页')]) for t in texts]))
        with patch.object(s,'chat',side_effect=scripted(response)) as chat:
            result=intel.summarize(s,rows,'knowledge','FAQ','zh',True)
            self.assertEqual(result,intel.summarize(s,rows,'knowledge','FAQ','zh',True))
            self.assertEqual(chat.call_count,5)
            self.assertEqual(result['fusion'],dict(status='done',merged=1,conflicts=1))
            a,b,c=result['items']
            self.assertEqual([r['id'] for r in a['refs']],['n0','n40'])
            self.assertEqual(a['variants'][1]['text'],'试验常见问题页')
            self.assertEqual(b['conflict'],c['conflict'])
            self.settings.update(SEMANTIC_FUSION=False)
            self.assertEqual(len(intel.summarize(s,rows,'knowledge','FAQ','zh',True)['items']),4)
            self.assertEqual(chat.call_count,5)
    @patch('backend.runtime_agent.run_hermes', reader)
    def test_failed_reconciliation(self):
        from backend.fusion import reconcile
        records=[mem.record(entry(i)) for i in range(3)]
        claims=[dict(text=str(i),refs=[dict(id=x['id'],quote='常见问题页')]) for i,x in enumerate(records)]
        invalid=['not json',[],[0,3],[0,True],[0,0],[1,-1]]
        for ids in invalid:
            raw=ids if isinstance(ids,str) else mem.wire(dict(groups=[dict(kind='equivalent',ids=ids)]))
            with patch.object(s,'chat',return_value=raw):
                copy,report=reconcile(s,claims,[{1},{2},{2}],records,False)
                self.assertEqual(copy,claims)
                self.assertEqual(report['status'],'fallback')
        records[1]['p']='Events'
        with patch.object(s,'chat',return_value='{"groups":[{"kind":"equivalent","ids":[0,1]}]}'):
            self.assertEqual(reconcile(s,claims,[{1},{2},{2}],records,False)[1]['status'],'fallback')
        with patch.object(s,'chat',side_effect=TimeoutError()):
            self.assertEqual(reconcile(s,claims,[{1},{2},{2}],records,False)[0],claims)
            self.assertEqual(reconcile(s,claims*27,[{1},{2},{2}]*27,records,False)[1]['status'],'fallback')

    def test_link_suggestions(self):
        rows=[{**entry(i),'p':p,'body':'风险：'+text+'。备注不可发送'} for i,(p,text) in enumerate(
            [('FAQ','样本太少'),('Samples','训练数据不足'),('FAQ','数据量不够')])]
        s.update(dict(rev=0,rows=rows))
        clips=[dict(id=x['id'],p=x['p'],kind='risk',version=1,quote=x['body'].split('。')[0]) for x in rows]
        def run(choices,rev=1):
            return s.dispatch('/project-links',dict(rev=rev,clips=choices))
        with patch.object(s,'chat',return_value='{"pairs":[[1,0],[0,1]]}') as chat:
            self.assertEqual(run(clips),dict(pairs=[(0,1)]))
            payload=chat.call_args.args[1]
            self.assertNotIn('FAQ',payload)
            self.assertNotIn('Samples',payload)
            self.assertNotIn('备注',payload)
            self.assertEqual(set(json.loads(payload)[0]),{'id','kind','quote','project'})
            for bad in [[clips[0],clips[2]],clips*2,clips[:1],[{**clips[0],'quote':'不存在'},clips[1]],
                        [{**clips[0],'version':2},clips[1]],[{**clips[0],'p':'Samples'},clips[1]]]:
                with self.assertRaises(ValueError):
                    run(bad)
            with self.assertRaises(ValueError):
                run(clips,0)
            self.assertEqual(chat.call_count,1)
        for invalid in [[0,2],[True,0],[0,4],[0,0],[0,1,2]]:
            with patch.object(s,'chat',return_value=mem.wire(dict(pairs=[invalid]))):
                with self.assertRaises(ValueError):
                    run(clips)
        rows[0]['decisions']=[dict(quote=clips[0]['quote'],state='withdrawn',version=1)]
        s.update(dict(rev=1,rows=rows))
        with patch.object(s,'chat') as chat:
            with self.assertRaises(ValueError):
                run(clips,2)
            chat.assert_not_called()

    def test_partitioned_fusion(self):
        from backend import fusion
        records=[mem.record(entry(i)) for i in range(162)]
        # Slot numbers are transport metadata, not quantities in the asserted fact.
        items=[dict(text='baseline '+chr(0x4e00+i),refs=[dict(id=r['id'],quote='常见问题页')]) for i,r in enumerate(records)]
        items[0]['text']='specialkeyword first'
        items[-1]['text']='specialkeyword last'
        origins=[{i//81} for i in range(162)]
        def run():
            return fusion.reconcile(s,items,origins,records,True)
        def compare(_,payload):
            batch=json.loads(payload)
            self.assertLessEqual(len(payload),18000)
            self.assertLessEqual(len(batch),80)
            self.assertNotIn('_slot',payload)
            return mem.wire(dict(groups=[dict(kind='equivalent',ids=[0,1])]))
        with patch.object(s,'chat',side_effect=compare) as chat:
            out,report=run()
            self.assertEqual(report['status'],'partitioned')
            self.assertEqual(report['covered'],162)
            self.assertEqual(report['windows'],3)
            self.assertEqual([r['id'] for r in out[0]['refs']],['n0','n161'])
            self.assertEqual(len(out),159)
            self.assertEqual(len({r['id'] for x in out for r in x['refs']}),162)
            self.assertNotIn('_slot',mem.wire(out))
            self.assertEqual((out,report),run())
            self.assertEqual(chat.call_count,3)
        self.settings.update(MODEL_NAME='timeout')
        with patch.object(s,'chat',side_effect=['{"groups":[{"kind":"conflict","ids":[0,1]}]}',TimeoutError()]):
            out,report=run()
            self.assertEqual(report['failed'],1)
            self.assertEqual(report['covered'],80)
            self.assertEqual(len(out),162)
            self.assertEqual(out[0]['conflict'],out[-1]['conflict'])
            self.assertNotIn('conflict',items[0])
        for x in items:
            x['text']+=' extensive review'*65
        with patch.object(s,'chat',return_value='{"groups":[]}') as chat:
            out,report=run()
            self.assertEqual(out,items)
            self.assertLess(report['covered'],len(out))
            self.assertEqual(report['windows'],8)
            self.assertTrue(all(len(c.args[1])<=18000 for c in chat.call_args_list))

    def test_calibration(self):
        with patch.object(s,'chat',return_value='{"groups":[{"kind":"equivalent","ids":[0,6]},{"kind":"conflict","ids":[1,4]}]}') as chat:
            self.assertTrue(all(s.dispatch('/calibrate',{}).values()))
            self.assertEqual(len(json.loads(chat.call_args.args[1])),8)
        with patch.object(s,'chat',return_value='{"groups":[{"kind":"conflict","ids":[2,5]}]}'):
            out=s.dispatch('/calibrate',{})
            self.assertFalse(out['change'] or out['same'] or out['clash'])
        with patch.object(s,'chat',return_value='invalid'):
            self.assertFalse(s.dispatch('/calibrate',{})['available'])
    @patch('backend.runtime_agent.run_hermes', reader)
    def test_review_inheritance(self):
        self.settings.update(AUTO_WIKI=True,MODEL_NAME='test',MODEL_URL='mock')
        rows=[entry(i) for i in range(41)]
        def refresh(rev):
            s.update(dict(rows=rows,rev=rev))
            def answer(system,payload):
                data=json.loads(payload)
                if isinstance(data,list):
                    return '{"groups":[{"kind":"equivalent","ids":[1,0]}]}'
                row=data['records'][0]
                return mem.wire(dict(items=[dict(text='组内常见问题清单' if row['id']=='n0' else '组内常见问题列表',refs=[dict(id=row['id'],quote='常见问题页')])]))
            with patch.object(s,'chat',side_effect=scripted(answer)):
                self.assertTrue(intel.wiki_once(s))
            return intel.editions(s,'FAQ')['pages'][0]
        base=refresh(0)
        def review(page,action):
            return intel.review_edition(s,dict(edition=page['id'],project='FAQ',group=0,action=action,head=0,reason='核对清单'))
        self.assertTrue(review(base,'merge'))
        rows[4]['body']='无关更改'
        newer=refresh(1)
        carry=newer['reviews']['0'][0]
        self.assertEqual(carry['fromEdition'],base['id'])
        self.assertEqual(carry['action'],'merge')
        self.assertEqual(carry['reason'],'核对清单')
        self.assertIsNone(review(newer,'merge'))
        self.assertTrue(review(newer,'reset'))
        rows[4]['body']='另一无关更改'
        reset=refresh(2)
        self.assertFalse(reset['reviews'])
        self.assertTrue(review(reset,'split'))
        rows[0]['body']+='。新约束'
        changed=refresh(3)
        self.assertFalse(changed['reviews'])
        self.assertTrue(review(changed,'merge'))
        rows[0]['versions']=[{'title':'earlier'}]
        self.assertFalse(refresh(4)['reviews'])


    @patch('backend.runtime_agent.run_hermes', reader)
    def test_edition_review(self):
        self.settings.update(AUTO_WIKI=True,MODEL_NAME='test',MODEL_URL='mock')
        rows=[entry(i) for i in range(41)]
        s.update(dict(rows=rows,rev=0))
        def answer(system,payload):
            data=json.loads(payload)
            if isinstance(data,list):
                return '{"groups":[{"kind":"equivalent","ids":[1,0]}]}'
            row=data['records'][0]
            return mem.wire(dict(items=[dict(text='候选常见问题列表' if row['id']=='n0' else '候选常见问题清单',refs=[dict(id=row['id'],quote='常见问题页')])]))
        with patch.object(s,'chat',side_effect=scripted(answer)):
            self.assertTrue(intel.wiki_once(s))
        page=intel.editions(s,'FAQ')['pages'][0]
        self.assertTrue(page['editable'])
        self.assertEqual(page['sources']['n0']['version'],1)
        data=dict(project='FAQ',edition=page['id'],group=0,action='split',reason='不同样本',head=0)
        review=lambda **patches:s.dispatch('/edition-review',{**data,**patches})
        for invalid in [dict(action='delete'),dict(reason=' '),dict(group=1),dict(group=False)]:
            with self.assertRaises(ValueError):
                review(**invalid)
        self.assertIsNone(review(project='Events'))
        first=review()['pages'][0]
        self.assertEqual(first['reviews']['0'][0]['action'],'split')
        self.assertIsNone(review(action='merge'))
        head=first['reviews']['0'][-1]['seq']
        second=review(action='reset',head=head,reason='重新核对')['pages'][0]
        head=second['reviews']['0'][-1]['seq']
        third=review(action='merge',head=head,reason='清单一致')['pages'][0]
        self.assertEqual([e['action'] for e in third['reviews']['0']],['split','reset','merge'])
        self.assertEqual(third['items'],page['items'])
        self.assertEqual(third['sources'],page['sources'])
        rows[0]['body']='更新后的原文'
        s.update(dict(rows=rows,rev=1))
        self.assertIsNone(review(action='reset',head=third['reviews']['0'][-1]['seq']))
        s.setup()
        archived=intel.editions(s,'FAQ')['pages'][0]
        self.assertFalse(archived['editable'])
        self.assertEqual(archived['reviews'],third['reviews'])
        self.assertEqual(archived['sources']['n0']['title'],'文章内容评审')
    def test_identity_replay(self):
        base=entry(1)
        event=dict(batch='a',person='b',project='FAQ',total=1,label='编辑乙',name='小编',
                   version=1,reason='清单',at='2026-12-12T10:00:00.000Z')
        row=dict(base,identityLog=[event])
        undo=dict(event,batch='c',undo='a',reason='有同名人员')
        # The cutoff is inclusive. Separate transactions can share a clock tick
        # on Windows, so give each revision its own deterministic knowledge time.
        before='2026-12-12T10:00:00.000000+00:00'
        after='2026-12-12T10:00:01.000000+00:00'
        with patch.object(mem,'now',return_value=before) as clock:
            s.update(dict(rows=[base],rev=0))
            clock.return_value=after
            s.update(dict(rows=[row],rev=1))
            clock.return_value='2026-12-12T10:00:02.000000+00:00'
            s.update(dict(rows=[dict(base,identityLog=[event,undo])],rev=2))
            current=s.dispatch('/journal',{})
        self.assertNotIn('identityLog',s.dispatch('/journal',dict(until=before))['rows'][0])
        self.assertEqual(s.dispatch('/journal',dict(until=after))['rows'][0]['identityLog'],[event])
        self.assertTrue(current['ok'])
        self.assertEqual(current['rows'][0]['identityLog'],[event,undo])
        self.assertNotIn('identityLog',mem.record(current['rows'][0]))

    @patch('backend.runtime_agent.run_hermes', reader)
    def test_identity_and_quantity_guards(self):
        from backend import fusion
        event=dict(batch='b1',person='person-A',project='FAQ',total=1,label='编辑乙（内容组）',name='编辑乙',
                   version=1,reason='private reviewer text',at='2026-12-12T10:00:00.000Z')
        rows=[{**entry(i),'body':'@编辑乙 对接试点'} for i in range(41)]
        rows[0]['identityLog']=[event]
        rows[-1]['identityLog']=[dict(event,batch='b2',person='person-B')]
        records=[fusion.annotated(x,{}) for x in rows]
        def answer(system,payload):
            self.assertNotIn('private reviewer text',payload)
            self.assertNotIn('person-A',payload)
            self.assertNotIn('_bindings',payload)
            data=json.loads(payload)
            if isinstance(data,list):
                return '{"groups":[{"kind":"equivalent","ids":[1,0]}]}'
            row=data['records'][0]
            return mem.wire(dict(items=[dict(text='编辑乙对接',refs=[dict(id=row['id'],quote='编辑乙')])]))
        with patch.object(s,'chat',side_effect=scripted(answer)):
            d=intel.summarize(s,records,'knowledge','FAQ','zh',True)
            self.assertEqual(d['fusion']['blocked'],1)
            self.assertEqual([x['refs'][0]['id'] for x in d['items']],['n0','n40'])
            records[-1]['_bindings']['编辑乙']='person-A'
            d=intel.summarize(s,records,'knowledge','FAQ','zh',True)
            self.assertEqual(len(d['items']),1)
        source={x['id']:x for x in records}
        for a,b in [('准确率 80%','准确率 90%'),('2026-01-01 试验','2026-01-02 试验')]:
            claims=[dict(text=v,refs=[dict(id='n1',quote='试点')]) for v in (a,b)]
            self.assertTrue(fusion.blocked([0,1],claims,source))

    @patch('backend.runtime_agent.run_hermes', reader)
    def test_large(self):
        self.settings.update(AUTO_WIKI=True,MODEL_NAME='test',MODEL_URL='mock')
        rows=[entry(i) for i in range(126)]
        def answer(instruction,raw):
            batch=json.loads(raw)['records']
            return mem.wire({'items':[dict(text='常见问题页',refs=[dict(id=batch[0]['id'],quote='常见问题页')])]})
        with patch.object(s,'chat',side_effect=scripted(answer)) as chat:
            s.update(dict(rows=rows,rev=0))
            intel.wiki_once(s)
            result=intel.editions(s,'FAQ')
            self.assertEqual(result['status'],'ready')
            self.assertEqual(result['pages'][0]['batches'],4)
            self.assertEqual(len(result['pages'][0]['items'][0]['refs']),4)
            rows[0]['body']+='补充'
            s.update(dict(rows=rows,rev=1))
            self.assertFalse(intel.editions(s,'FAQ')['pages'][0]['current'])
            intel.wiki_once(s)
            self.assertEqual(chat.call_count,10)
            self.assertEqual(len(intel.editions(s,'FAQ')['pages']),2)
    def test_projected_work(self):
        from backend import fusion
        rows = [{**entry(i), 'taskMode': 'legacy', 'day': f'2024-01-0{i+1}', 'body': text} for i, text in enumerate([
            '明天提交报告。风险：样本不足。', '报告延期至周五。', '报告已提交。样本已补齐。',
            '明天提交报告。', '听说，报告已提交。'])]
        before = json.dumps(rows)
        source = {x['id']: x for x in rows}
        old = mem.projected(rows[:2])['n0']
        self.assertEqual(old['workStates']['明天提交报告']['when'], '2024-01-05')
        full = mem.projected(rows)
        self.assertEqual(full['n0']['closed'], ['明天提交报告'])
        self.assertEqual(full['n0']['workStates']['风险：样本不足']['state'], 'resolved')
        self.assertEqual(full['n3']['closed'], [])
        self.assertEqual(full['n4']['eventStates']['听说，报告已提交'], 'waiting')
        self.assertEqual(fusion.annotated(rows[0], source), full['n0'])
        self.assertEqual(intel.groups(rows)['FAQ'][0], full['n0'])
        self.assertEqual(json.dumps(rows), before)
        self.assertNotIn('workStates', mem.projected(rows[:1])['n0'])
        for extra in [{'p':'Other'}, {'wiki':True}, {'demo':True}, {'day':'2099-01-01'}]:
            self.assertEqual(mem.projected([rows[0], {**rows[2], **extra}])['n0']['closed'], [])
        s.update(dict(rows=rows,rev=0))
        result = intel.agent(s,dict(q='提交报告',project='FAQ'))
        self.assertEqual(next(r for r in result['records'] if r['id']=='n0')['closed'], ['明天提交报告'])
        restricted = intel.agent(s,dict(q='提交报告',project='FAQ',end='2024-01-02'))
        first = next(r for r in restricted['records'] if r['id']=='n0')
        self.assertEqual(first['closed'], [])
        self.assertEqual(first['workStates'], old['workStates'])
        with patch.object(intel, 'summarize', return_value={}) as summary:
            intel.synthesize(s,dict(ids=['n0','n1'],mode='period',rev=1))
            self.assertEqual(summary.call_args.args[1][0]['workStates'],old['workStates'])
        for text,expected in [('报告已取消。','cancelled'), ('报告重新开启。','reopened')]:
            notes = rows[:2] + ([rows[2]] if expected=='reopened' else [])
            state = mem.projected(notes + [{**rows[3],'body':text}])['n0']
            self.assertEqual(state['workStates']['明天提交报告']['state'],expected)
            self.assertNotIn('when',state['workStates']['明天提交报告'])
            self.assertFalse(state['closed'])

    def test_sag_scope(self):
        s.update(dict(rows=[entry(1)],rev=0))
        with patch.object(s,'MODE','sag-text'), patch.object(s,'sag',return_value='fictional result') as cli:
            query=dict(q='文章',sag=True,rev=1)
            for limits in [dict(project='FAQ'),dict(project=''),dict(start='2024-01-01'),
                           dict(end='2027-02-01'),dict(ids=['n1']),dict(ids=[])]:
                data={**query,**limits}
                self.assertEqual(s.dispatch('/agent',data)['sagText'],'')
                self.assertNotIn('evidence',s.dispatch('/ask',data))
                cli.assert_not_called()
            self.assertEqual(s.dispatch('/agent',query)['sagText'],'fictional result')
            cli.assert_called_once_with('文章')

    def test_search(self):
        s.update(dict(rows=[entry(1),entry(2,demo=True)],rev=0))
        self.settings.update(EMBED_URL='mock',EMBED_NAME='embed')
        with patch.object(mem,'embed',side_effect=lambda texts,opt:[[1,0] for t in texts]):
            r=intel.agent(s,dict(q='image',semantic=True))
            self.assertEqual([x['id'] for x in r['records']],['n1'])
            self.assertIn('RRF',r['steps'][0]['tool'])
        self.assertEqual(len(intel.agent(s,dict(q='文章'))['records']),1)
    def check_work_memory_transport(self, client):
        # Send the same fields as the React workbench, including inactive options.
        self.settings.update(SERVER='fastapi')
        query = dict(q='文章', role='research', project=None, start='', end='', rev=1,
                     lang='zh', use=False, semantic=False, sag=False, sagContext=False,
                     validOn='', knownAt='', previous=[])
        with patch.object(s, 'MODE', 'sag-fast'), patch.object(s, 'sag') as external:
            at = client.post('/journal', json={}).json()['first']
            for fields in ({}, dict(validOn='2026-12-03', knownAt=at, ids=['n1'], sag=True, sagContext=True),
                           dict(ids=[], sag=True), dict(validOn='2026-12-02')):
                request = dict(query, **fields)
                response = client.post('/agent', json=request)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json(), s.dispatch('/agent', request))
            external.assert_not_called()
            for invalid in (dict(ids=None), dict(sagContext='true'), dict(unknown=True), dict(rev=None)):
                self.assertEqual(client.post('/agent', json=dict(query, **invalid)).status_code, 400)
        self.settings.pop('SERVER')

    @unittest.skipUnless(os.getenv('TEST_PLUS'),'optional dependencies')
    def test_plus(self):
        from fastapi.testclient import TestClient
        from backend.enhanced import create_app,backup
        from backend.office import extract_text
        import io,base64,docx
        doc=docx.Document()
        doc.add_paragraph('FAQ')
        f=io.BytesIO()
        doc.save(f)
        self.assertEqual(extract_text(dict(ext='docx',data=base64.b64encode(f.getvalue())))['text'],'FAQ')
        import openpyxl
        book=openpyxl.Workbook()
        book.active['A1']='newsletter'
        f=io.BytesIO()
        book.save(f)
        self.assertIn('newsletter',extract_text(dict(ext='xlsx',data=base64.b64encode(f.getvalue())))['text'])
        s.update(dict(rows=[entry(1)],rev=0))
        backup(s)
        self.assertEqual(len(list((s.DATA/'daily').glob('*.sqlite3'))),1)
        with TestClient(create_app(s),base_url='http://'+s.HOST) as c:
            self.assertEqual(c.post('/agent',json={}).status_code,403)
            c.headers['Origin']='http://'+s.HOST
            self.assertEqual(c.post('/agent',json={'q':'文章','rev':1}).json()['records'][0]['id'],'n1')
            self.check_work_memory_transport(c)
            self.assertEqual(c.post('/save',json={'rows':[],'rev':0}).status_code,409)
if __name__=='__main__':
    unittest.main()

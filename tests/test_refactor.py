"""End-to-end development contracts, independent of provider credentials."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import server as s
from tests.review_fixture import reader
from backend import memory_engine as mem, tools, runtime_agent
from tests.test_core import note, stamp


class Refactor(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.config = {}
        for ctx in [patch.object(s,'DATA',Path(temp.name)),patch.object(s,'AUTO',False),
                    patch.object(s,'cfg',self.config),patch.object(s,'opt',self.config.get)]:
            ctx.start()
            self.addCleanup(ctx.stop)
        clock = patch.object(mem,'now',return_value=stamp(8))
        self.clock=clock.start()
        self.addCleanup(clock.stop)
        s.setup()
        self.owner=dict(subject='星桥',predicate='owner',object='林工',
                        valid_from='2026-04-05',quote='4 月 5 日开始由林工负责星桥项目')
        self.phase=dict(subject='星桥',predicate='phase',object='试用',
                        valid_from='2026-04-08',quote='今天正式进入试用阶段')
        self.save([note(),dict(note('n2'),body='星桥改由许工负责。'),dict(note('out','海桥'),body='PRIVATE')])

    def state(self):
        with s.db() as c:
            return s.state(c)

    def save(self,rows):
        return s.update(dict(rev=self.state()['rev'],rows=rows))

    def accept(self,*changes,key='n'):
        return s.dispatch('/facts',dict(id=key,project='星桥',rev=self.state()['rev'],
                                        confirm=True,changes=list(changes)))['changes']

    def read(self,tool='timeline.query',args=None,**kw):
        return s.dispatch('/core',dict(tool=tool, args=args or {},scope=dict({'project':'星桥'},**kw)))['result']

    def test_edit_reanchors_only_unchanged_sentences(self):
        a,b=self.accept(self.owner,self.phase)
        before=self.state()['rows']
        self.clock.return_value=stamp(9)
        before[0]['body']='会议纪要。\n'+before[0]['body']+'\n已通知。'
        before[0]['versions']=[note()]
        self.save(before)
        x,y=self.read()
        self.assertEqual([x['id'],y['id']],[a['id'],b['id']])
        self.assertEqual(x['evidence']['start'],len('会议纪要。\n'))
        self.assertEqual(x['evidence']['version'],2)
        self.assertEqual(self.read(knownAt=stamp(8))[0]['evidence']['version'],1)
        self.clock.return_value=stamp(10)
        before[0]['body']=before[0]['body'].replace('林工','许工')
        self.save(before)
        self.assertEqual([f['id'] for f in self.read()],[b['id']])
        self.assertEqual(len(self.read(knownAt=stamp(9))),2)
        self.assertEqual(self.read('revision.history',dict(id='n'))[0]['status'],'Stale')

    def test_cross_note_revision_and_effective_cutoff(self):
        old,=self.accept(self.owner)
        self.clock.return_value=stamp(10)
        new,=self.accept(dict(self.owner,object='许工',valid_from='2026-04-07',quote='星桥改由许工负责',
                              replaces=old['id'],reason='交接',transition=True),key='n2')
        self.assertEqual(self.read(validOn='2026-04-06')[0]['object'],'林工')
        self.assertEqual(self.read(validOn='2026-04-07')[0]['id'],new['id'])
        self.assertEqual(self.read(validOn='2026-04-08',knownAt=stamp(9))[0]['object'],'林工')
        self.assertNotIn('许工',str(self.read('revision.history',dict(id='n'),ids=['n'])))
        self.assertEqual(self.read('revision.history',dict(id='n'),knownAt=stamp(9))[0]['known_to'],'')
        self.assertIn('交接',str(self.read('revision.history',dict(id='n2'))))
        self.assertEqual(self.read('revision.history',dict(id='out')),[])

    def test_no_silent_truncation(self):
        strings=['事项%03d'%i for i in range(30)]
        self.save([dict(note(),body='\n'.join(strings))])
        self.accept(*(dict(self.phase,object=q,quote=q,predicate='task') for q in strings))
        self.assertEqual(len(self.read()),30)
        self.assertEqual(len(self.read('state.compare',dict(day='2026-04-01'))['added']),30)
        self.assertEqual(len(self.read('entity.resolve',dict(query='事项'))),30)

    def test_proposal_tools_never_commit(self):
        proposed=self.read('fact.propose',dict(id='n',changes=[self.owner]))
        self.assertFalse(proposed['committed'])
        self.assertEqual(proposed['changes'][0]['status'],'Proposed')
        self.assertEqual(self.read(),[])
        self.assertTrue(self.read('journal.append',dict(day='2026-04-08',title='会议',body='记录'))['proposal'])
        self.assertEqual(self.state()['rev'],1)
        with self.assertRaises(ValueError):
            self.read('fact.propose',dict(id='n',changes=[self.owner],confirm=True))
        with self.assertRaises(ValueError):
            self.read('fact.propose',dict(id='out',changes=[self.owner]))
        with self.assertRaises(ValueError):
            self.read('journal.append',dict(day='2026-04-08',title='秘密',body='记录'),knownAt=stamp(8))
        a,=self.accept(self.owner)
        self.assertTrue(self.read('evidence.verify',dict(id='n',quote=self.owner['quote']))['verified'])
        self.assertFalse(self.read('evidence.verify',dict(id='out',quote='PRIVATE'))['verified'])
        self.clock.return_value=stamp(9)
        self.assertFalse(self.read('fact.correct',dict(id='n',changes=[dict(retract=a['id'],reason='修正')]))['committed'])
        self.assertEqual(self.state()['rev'],2)

    def test_hermes_journal_and_wiki(self):
        self.config.update(DRAFT_MEMORY=True,AGENT_RUNTIME='hermes',MODEL_NAME='fixture', MODEL_URL='https://invalid/chat/completions')
        def agent(srv,instruction,message,schemas,invoke):
            self.assertNotIn('PRIVATE',str(message))
            if 'draft' in message:
                self.assertFalse(message.get('history'))
                rows=invoke('look_up',{'query':'星桥'})
                self.assertNotIn('PRIVATE',str(rows))
                return json.dumps(dict(items=[dict(text=message['draft'],project='星桥',evidence='星桥',fields=[],facts=[])]))
            return json.dumps(dict(items=[dict(text='负责人',refs=[dict(id='n',quote='林工')])]))
        with patch.object(runtime_agent,'run_hermes',side_effect=agent) as fn, patch.object(s,'chat',return_value='{"verdicts":[{"index":0,"verdict":"supported"}]}'):
            result=s.dispatch('/suggest',dict(version=3,agent=True,memory=True,rev=1,projects=['星桥'],selected='星桥',draft='星桥例会'))
            self.assertEqual(result['runtime'],'Hermes Agent')
            self.config.update(AUTO_WIKI='true')
            with s.db() as c:
                s.intel.queue(s,c,[r for r in self.state()['rows'] if r['p']=='星桥'])
            self.assertTrue(s.intel.wiki_once(s))
            self.assertGreaterEqual(fn.call_count,2)
            self.assertEqual(s.intel.editions(s,'星桥')['pages'][0]['runtime'],'Hermes Agent')

    def test_alias_is_a_versioned_proposal_not_a_global_rename(self):
        self.save([dict(note(),body="林工又名林涛。"+note()['body']),dict(note("out","海桥"),body="林工负责海桥")])
        args=dict(id='n',canonical='林工',alias='林涛',day='2026-04-08',quote='林工又名林涛')
        request=self.read('entity.merge',args)['proposal']
        self.assertEqual(self.read('entity.resolve',dict(query='林涛')),[])
        a,b=self.accept(self.owner,*request['changes'])
        who,=self.read('entity.resolve',dict(query='林涛'))
        self.assertEqual((who['name'],who['type'],who['aliases']),('林工','Person',['林涛']))
        self.assertEqual(who['id'],self.read('entity.resolve',dict(query='林工'))[0]['id'])
        self.assertEqual(self.read('entity.resolve',dict(query='林涛'),validOn='2026-04-06'),[])
        para=self.read('wiki.propose',dict(id='n',quote=args['quote'],text='林工负责'))['proposal']
        self.assertEqual(para['status'],'Proposed')
        with self.assertRaises(ValueError):
            self.read('wiki.propose',dict(id='out',quote='林工负责海桥',text='越界'))
        with self.assertRaises(ValueError):
            self.read('entity.merge',dict(args,alias='林工'))
        self.clock.return_value=stamp(9)
        self.accept(dict(retract=b['id'],reason='同名'))
        self.assertEqual(self.read('entity.resolve',dict(query='林涛')),[])

    def test_typed_facts_and_full_impact_paths(self):
        import workstrand
        lines=['组件%d 依赖 底座'%i for i in range(26)]
        self.save([dict(note(),body='\n'.join(lines+['发布决定','编写说明']))])
        self.accept(*(dict(self.owner,subject='组件%d'%i,predicate='dependsOn',object='底座',quote=line)
                      for i,line in enumerate(lines)),
                    dict(self.owner,predicate='decision',object='发布决定',quote='发布决定'),
                    dict(self.owner,predicate='task',object='编写说明',quote='编写说明'))
        self.assertEqual(len(self.read('relation.traverse',dict(entity='底座'))),26)
        from backend import work_memory as wm
        session=wm.EvidenceSession(s,wm.Scope.parse(dict(project='星桥')),self.state()['rev'])
        path=tools.Reader(session).invoke('relation_traverse',dict(entity='底座'))
        self.assertEqual((len(path['items']),path['omitted']),(24,2))
        self.assertEqual([r['id'] for r in path['records']],['n'])
        self.assertEqual(session.audit[0]['sources'],['n'])
        report=workstrand.analyze(self.state()['rows'],'星桥','2026-04-10')
        self.assertEqual(report['decisions'][0]['state'],'confirmed')
        self.assertEqual(report['tasks'][0]['origin'],'fact')
        self.assertEqual(len(self.read('task.list')),1)
        self.assertTrue(self.read('decision.history'))

    @patch('backend.runtime_agent.run_hermes', reader)
    def test_wiki_recomputes_only_changed_sources(self):
        self.config.update(AUTO_WIKI='true', MODEL_NAME='mock', MODEL_URL='http://local',SEMANTIC_FUSION='false')
        rows=self.state()['rows'][:2]
        self.save(rows)
        batches=[]
        def respond(server,raw,batch,lang):
            batches.append([r['id'] for r in batch])
            return dict(omitted=0,items=[dict(text=r['body'],refs=[dict(id=r['id'],quote=r['body'])]) for r in batch])
        with patch.object(s,'chat',return_value='{}'),patch.object(s.intel,'review',side_effect=respond):
            self.assertTrue(s.intel.wiki_once(s))
            first,=s.intel.editions(s,'星桥')['pages']
            rows[1]['body']='已通知许工。'
            self.clock.return_value=stamp(10)
            self.save(rows)
            self.assertTrue(s.intel.wiki_once(s))
            new,old=s.intel.editions(s,'星桥')['pages']
            self.assertEqual(batches[-1],['n2'])
            self.assertIn(first['items'][0],new['items'])
            self.assertNotIn('改由',str(new['items']))
            self.assertEqual(new['delta']['retained'],1)
            self.assertEqual(new['delta']['changed'],['n2'])
            self.assertFalse(s.intel.wiki_once(s))

    def test_pinned_view_and_desktop_configuration(self):
        import runpy, sys
        from unittest.mock import MagicMock
        self.save([note(),dict(note('n2'),body='阶段：验证 | 2026-04-07')])
        self.accept(self.owner,self.phase)
        request=dict(view='timeline',rev=3,project='星桥',validOn='2026-04-06',baseline='2026-04-09')
        view=s.dispatch('/journal',request)
        self.assertEqual(view['facts'],self.read(validOn=request['validOn']))
        self.assertEqual(view['previous'],self.read(validOn=request['baseline']))
        self.assertEqual(len(view['rows']),1)
        self.assertIsNone(s.dispatch('/journal',dict(request,rev=0)))
        with self.assertRaises(ValueError):
            s.dispatch('/journal',dict(request,extra=True))
        fake=MagicMock()
        with patch.dict(sys.modules,{'tkinter':fake}),patch.object(Path,'exists',return_value=False):
            runpy.run_path('configure.py')
        choices=[c.kwargs['values'] for c in fake.ttk.Combobox.call_args_list]
        self.assertFalse(any('basic' in c for c in choices))

    def test_only_hermes_even_with_a_legacy_config(self):
        from backend import work_memory as wm
        self.config.update(AGENT_RUNTIME='basic',MODEL_URL='https://invalid/chat/completions',MODEL_NAME='test')
        self.assertEqual(s.entry.preferences(s)['runtime'],'hermes')
        self.assertFalse(any(hasattr(wm,k) for k in ('run','answer','runtime','DRAFT_TOOLS')))
        with patch.object(runtime_agent,'run_hermes',return_value='{}') as run:
            self.assertEqual(s.chat('check','{}'),'{}')
            self.assertEqual(run.call_args.args[3],[])
        with patch.object(runtime_agent,'run_hermes',side_effect=RuntimeError()),patch.object(s,'chat') as direct:
            result=s.dispatch('/agent',dict(q='谁负责',project='星桥',use=True,rev=1))
            self.assertTrue(result['fallback'])
            self.assertEqual(result['runtime'],'local')
            self.assertFalse(result['items'])
            direct.assert_not_called()

    def test_empty_malformed_and_rejected_answers_have_distinct_diagnostics(self):
        self.config.update(MODEL_URL='https://invalid/chat/completions',MODEL_NAME='test')
        def query(raw,verdict='{}'):
            def answer(server,instruction,payload,schemas,invoke):
                # Expand only an original returned by a prior answer-turn read.
                invoke('look_up',dict(query=payload['question']))
                invoke('open_record',dict(id='n'))
                return raw
            with patch.object(runtime_agent,'run_hermes',answer),patch.object(s,'chat',return_value=verdict):
                got=s.dispatch('/agent',dict(q='谁负责',project='星桥',use=True,rev=1))
            self.assertNotIn('SECRET',str(got))
            return got['failureStage']
        self.assertEqual(query('SECRET'),'answer format')
        self.assertEqual(query('{"items":[]}'),'empty answer')
        self.assertEqual(query('{"items":[{"text":"错","refs":[{"id":"n","quote":"SECRET"}]}]}'),'citation')
        answer='{"items":[{"text":"星桥归林工","refs":[{"id":"n","line":1}]}]}'
        self.assertEqual(query(answer,'SECRET'),'review format')
        self.assertEqual(query(answer,'{"verdicts":[{"index":0,"verdict":"insufficient"}]}'),'unsupported')

    def test_snapshot_tool_presents_copyable_refs_for_each_original(self):
        self.accept(self.owner,self.phase)
        self.config.update(MODEL_URL='https://invalid/chat/completions',MODEL_NAME='test')
        def answer(server,instruction,payload,schemas,invoke):
            # Both originals contain the question's verb, independent of project metadata.
            rows=invoke('look_up',dict(query=payload['question']))
            self.assertEqual({r['id'] for r in rows},{'n','n2'})
            refs=[r['citation'] for r in rows]
            self.assertEqual(refs,[dict(id=r['id'],line=1) for r in rows])
            return json.dumps(dict(items=[dict(text='星桥有两条记录',refs=refs)]))
        with patch.object(runtime_agent,'run_hermes',answer),patch.object(s,'chat',
                return_value='{"verdicts":[{"index":0,"verdict":"supported"}]}'):
            got=s.dispatch('/agent',dict(q='谁负责',project='星桥',use=True,rev=2,validOn='2026-04-09'))
        self.assertFalse(got['fallback'])
        self.assertEqual({r['quote'] for r in got['items'][0]['refs']},{note()['body'],'星桥改由许工负责。'})

    def test_linear_evidence_and_tool_boundaries(self):
        from backend import work_memory as wm
        owner,=self.accept(self.owner)
        self.clock.return_value=stamp(9)
        with self.assertRaises(ValueError):
            self.accept(dict(retract=owner['id'],reason='错锚'),key='n2')
        reader=tools.Reader(wm.EvidenceSession(s,wm.Scope.parse(dict(project='星桥')),2))
        with self.assertRaises(ValueError):
            reader.invoke('fact_correct',dict(id='n',changes=[]))
        self.assertFalse(reader.session.audit[0]['valid'])
        self.assertEqual(reader.invoke('open_record',dict(id='n'))[0]['id'],'n')
        self.assertEqual(reader.session.audit[-1]['sources'],['n'])
        self.assertNotIn('林工',str(reader.session.audit))
        with self.assertRaises(ValueError):
            self.read('fact.correct',dict(id='n',changes=[self.owner]))
        with self.assertRaises(ValueError):
            self.read('fact.propose',dict(id='n',changes=[]))
        self.assertFalse(self.read('evidence.verify',dict(id='n',quote='未签到'))['verified'])

    def test_real_comparison_rejects_empty_wrong_source_and_failed_runtime(self):
        from tests import core_eval as ev
        self.assertFalse(ev.judge('before',[],[],False)['passed'])
        replay=[dict(text='景工',refs=[dict(id='start',quote='云汀')])]
        self.assertFalse(ev.judge('backfill',replay,['start'],False)['passed'])
        replay[0]['refs']=[dict(id='late',quote='景工')]
        self.assertFalse(ev.judge('backfill',replay,['late'],True)['passed'])
        self.assertTrue(ev.judge('backfill',replay,['late'],False)['passed'])
        self.assertFalse(ev.judge('withdraw',replay,['conflict'],False)['passed'])

    def test_hermes_fact_candidates_are_not_commits(self):
        self.config.update(AGENT_RUNTIME='hermes',MODEL_URL='https://invalid/chat/completions',MODEL_NAME='mock')
        request=dict(suggest=True,rev=1,id='n',project='星桥')
        def answer(server,prompt,payload,schemas,invoke):
            self.assertEqual([t['name'] for t in schemas],['open_record'])
            self.assertEqual(invoke('open_record',dict(id='out')),[])
            self.assertNotIn('PRIVATE',str(payload))
            self.assertEqual(invoke('open_record',dict(id='n'))[0]['body'],note()['body'])
            with self.assertRaises(ValueError):
                invoke('open_record',dict(id='n'))
            return json.dumps(dict(changes=[self.owner,dict(self.owner,object='伪造'),dict(retract='a'),self.phase]))
        with patch.object(runtime_agent,'run_hermes',side_effect=answer) as call:
            for invalid in [dict(request,confirm=True),dict(request,id='out')]:
                with self.assertRaises(ValueError):
                    s.dispatch('/facts',invalid)
            call.assert_not_called()
            result=s.dispatch('/facts',request)
        self.assertEqual(result['candidates'],[self.owner,self.phase])
        self.assertEqual(result['omitted'],2)
        self.assertEqual(self.read(),[])
        self.assertEqual(self.state()['rev'],1)

    def test_hermes_tool_results_limit_is_explicit(self):
        from backend import work_memory as wm
        qs=['事项%03d'%i for i in range(30)]
        self.save([dict(note(),body='\n'.join(qs))])
        self.accept(*(dict(self.phase,object=q,quote=q,predicate='task') for q in qs))
        sess=wm.EvidenceSession(s,wm.Scope.parse(dict(project='星桥')),3)
        reader=tools.Reader(sess)
        timeline=reader.invoke('timeline_query',{})
        self.assertEqual((timeline['total'],timeline['omitted']),(30,6))
        self.assertEqual(timeline['records'][0]['id'],'n')
        self.assertEqual(reader.invoke('state_compare',dict(day='2026-04-01'))['added_omitted'],6)

    @patch('backend.runtime_agent.run_hermes', reader)
    def test_wiki_edit_during_generation_cannot_publish_old_claim(self):
        self.config.update(AUTO_WIKI='true',MODEL_NAME='mock',MODEL_URL='http://local')
        self.save([note()])
        def edit_while_reviewing(*args):
            self.config['AUTO_WIKI']='false'
            self.clock.return_value=stamp(10)
            self.save([dict(note(),body='已替换')])
            return dict(items=[dict(text='旧段落',refs=[dict(id='n',quote='林工')])],omitted=0)
        with patch.object(s,'chat',return_value='{}'),patch.object(s.intel,'review',side_effect=edit_while_reviewing):
            self.assertTrue(s.intel.wiki_once(s))
            self.assertEqual(s.intel.editions(s,'星桥')['pages'],[])

    def test_entity_lookup_offers_the_allowed_original_not_a_hash_as_proof(self):
        from backend import work_memory as wm
        self.accept(self.owner,self.phase)
        snapshot=wm.Scope.parse(dict(project='星桥',validOn='2026-04-06'))
        session=wm.EvidenceSession(s,snapshot,2)
        reader=tools.Reader(session)
        result=reader.invoke('entity_resolve',dict(query='林工'))
        self.assertEqual(result['records'][0]['id'],'n')
        self.assertNotEqual(result['items'][0]['id'],'n')
        self.assertEqual(session.audit[0]['sources'],['n'])
        self.assertNotIn('试用',str(result))
        self.assertNotIn('PRIVATE',str(result))
        self.assertEqual(session.sources,result['records'])
        reader.invoke('entity_resolve',dict(query='不存在'))
        with self.assertRaises(wm.ReadLimitError):
            reader.invoke('open_record',dict(id='out'))
        self.assertEqual(session.audit[-1]['denied'],'read_limit')
        self.assertNotIn('out',str(session.audit))

    def test_agent_reports_rejection_categories_without_logging_responses(self):
        self.config.update(AGENT_RUNTIME='hermes',MODEL_NAME='test',MODEL_URL='http://invalid/chat/completions')
        def reader(server,instruction,payload,schemas,invoke):
            invoke('look_up',dict(query=payload['question']))
            invoke('open_record',dict(id='n'))
            return json.dumps(dict(items=[
                dict(text='无效',refs=[dict(id='out',quote='PRIVATE')]),
                dict(text='错误摘录',refs=[dict(id='n',quote='伪造引文')]),
                dict(text='未经证实',refs=[dict(id='n',quote='林工')]),
                dict(text='与原文矛盾',refs=[dict(id='n',quote='试用')]),
                dict(text='不完整',refs=[]),
                dict(frame=dict(op='wrong'),refs=[])]))
        votes=dict(verdicts=[dict(index=0,verdict='insufficient'),dict(index=1,verdict='contradicted')])
        with patch.object(runtime_agent,'run_hermes',reader),patch.object(s,'chat',return_value=json.dumps(votes)):
            result=s.dispatch('/agent',dict(q='谁负责星桥',use=True,rev=1,project='星桥'))
        self.assertEqual(result['items'],[])
        self.assertEqual(result['omitted'],6)
        self.assertEqual(result['rejections'],dict(source=1,quote=1,insufficient=1,contradicted=1,format=1,frame=1))
        self.assertNotIn('PRIVATE',str(result))
        self.assertNotIn('伪造引文',str(result))
        rejections={}
        invalid=[dict(text='空引用',refs=[None])]*13
        dropped=s.intel.verify(json.dumps(dict(items=invalid)),[],rejections=rejections)
        self.assertEqual(dropped['omitted'],13)
        self.assertEqual(rejections,dict(format=12,limit=1))

    def test_retry_never_resets_the_real_request_budget_or_replaces_results(self):
        from tests import core_eval as ev
        root=s.DATA
        runs=[dict(case=tag,mode='hermes',passed=(tag!='before'),requests=2,
                   outOfScope=False,unexpectedWrite=False)
              for tag,*_ in ev.CASES]
        baseline=dict(complete=True,model=ev.MODEL,limit=ev.LIMIT,attempts=len(runs)*2,results=runs)
        original=json.dumps(baseline)
        (root/'results.json').write_text(original,encoding='utf8')
        b=ev.Broker(root,'fake')
        with self.assertRaises(ValueError):
            ev.retry_plan(root,b)
        for i in range(1,baseline['attempts']+1):
            (b.ledger/str(i)).touch()
        self.assertEqual(ev.retry_plan(root,b),{('before','hermes')})
        self.assertEqual((root/'results.json').read_text(encoding='utf8'),original)
        (root/'retry.json').touch()
        with self.assertRaises(ValueError):
            ev.retry_plan(root,b)
        with patch.object(ev.time,'sleep'):
            for i in range(ev.LIMIT-baseline['attempts']):
                b.reserve()
            with self.assertRaises(ValueError):
                b.reserve()
            self.assertEqual(b.count,72)


    def test_effective_claims_are_scoped_and_available_to_the_reviewer(self):
        self.accept(self.owner,self.phase)
        scope=dict(project='星桥',validOn='2026-04-06',knownAt=stamp(9),rev=2)
        result=self.read('evidence.get',dict(id='n'),**scope)
        claims=result[0]['effectiveFacts']
        self.assertEqual(claims,[dict(subject='星桥',predicate='owner',object='林工',status='Confirmed',
                                      valid_from='2026-04-05',quote=self.owner['quote'])])
        self.assertNotIn('试用',str(result))
        self.config.update(AGENT_RUNTIME='hermes',MODEL_NAME='test',MODEL_URL='http://invalid/chat/completions')
        def answer(server,instruction,payload,schemas,invoke):
            self.assertEqual(invoke('look_up',dict(query='林工'))[0]['effectiveFacts'],claims)
            return json.dumps(dict(items=[dict(text='林工负责',refs=[dict(id='n',quote=self.owner['quote'])])]))
        with patch.object(runtime_agent,'run_hermes',side_effect=answer),patch.object(s,'chat',
                return_value='{"verdicts":[{"index":0,"verdict":"supported"}]}') as reviewer:
            got=s.dispatch('/agent',dict(scope,q='谁负责',use=True))
        self.assertFalse(got['fallback'])
        reviewed=json.loads(reviewer.call_args.args[1])
        self.assertEqual(reviewed['snapshot'],dict(validOn=scope['validOn'],knownAt=scope['knownAt']))
        self.assertEqual(reviewed['records'][0]['effectiveFacts'],claims)
        self.assertNotIn('试用',str(reviewed))
        self.assertNotIn('PRIVATE',str(reviewed))

    def test_agent_line_refs_require_visible_complete_lines_and_semantic_review(self):
        self.save([dict(note(),body='记录。\r\n星桥交给林工。\n'+'甲'*1500+'撤回。')])
        self.config.update(AGENT_RUNTIME='hermes',MODEL_NAME='test',MODEL_URL='http://invalid/chat/completions')
        def answer(server,instruction,payload,schemas,invoke):
            self.assertTrue(invoke('look_up',dict(query='星桥'))[0]['truncated'])
            refs=[dict(id='n',line=2),dict(id='n',line=True),dict(id='n',line=0),
                  dict(id='n',line=3),dict(id='n',line=4),dict(id='n',line=2,quote='伪造'),
                  dict(id='out',line=1),dict(id='n',quote='伪造')]
            return json.dumps(dict(items=[dict(text='星桥交给林工',refs=[ref]) for ref in refs]))
        with patch.object(runtime_agent,'run_hermes',side_effect=answer),patch.object(s,'chat',
                return_value='{"verdicts":[{"index":0,"verdict":"insufficient"}]}') as reviewer:
            got=s.dispatch('/agent',dict(project='星桥',q='谁负责',use=True,rev=2))
        reviewer.assert_called_once()
        packet=json.loads(reviewer.call_args.args[1])
        self.assertEqual(packet['claims'],[dict(index=0,text='星桥交给林工',refs=[dict(id='n',quote='星桥交给林工。')])])
        self.assertNotIn('撤回',str(packet))
        self.assertFalse(got['fallback'])
        self.assertEqual(got['items'],[])
        self.assertEqual(got['omitted'],8)
        self.assertEqual(got['rejections']['insufficient'],1)

    def test_line_refs_preserve_both_sources_and_refuse_masked_or_ambiguous_lines(self):
        first=dict(note(),body='重复\n重复\n[excluded]\n\n林工负责。')
        other=dict(note('n2'),body='许工负责。')
        sources={r['id']:r for r in [first,other]}
        both=dict(text='两份记录冲突',refs=[dict(id='n',line=5),dict(id='n2',line=1)])
        bad=[dict(text='不可信',refs=[dict(id='n',line=i)]) for i in (1,2,3,4)]
        raw=json.dumps(dict(items=[both,*bad]))
        checked=s.intel.verify(raw,[first,other],originals=sources)
        self.assertEqual(checked,dict(items=[dict(text=both['text'],refs=[
            dict(id='n',quote='林工负责。'),dict(id='n2',quote='许工负责。')])],omitted=4))
        self.assertEqual(s.intel.verify(raw,[first,other])['items'],[])

    def test_dispute_is_not_leaked_to_restricted_or_clipped_sources(self):
        self.save([dict(note(),body='甲'*1600+'。'+note()['body']),dict(note('n2'),body='星桥改由许工负责。')])
        self.accept(self.owner)
        self.accept(dict(self.owner,object='许工',quote='星桥改由许工负责'),key='n2')
        opened=self.read('evidence.get',dict(id='n'))[0]
        self.assertEqual(opened['effectiveFacts'][0]['status'],'Disputed')
        scoped=self.read('evidence.get',dict(id='n'),ids=['n'])[0]
        self.assertEqual(scoped['effectiveFacts'][0]['status'],'Confirmed')
        hit=self.read('memory.search',dict(query='林工'),validOn='2026-04-09',ids=['n'])[0]
        self.assertTrue(hit['truncated'])
        self.assertNotIn('林工',str(hit))
        self.assertNotIn('effectiveFacts',hit)


class EvaluationKeys(unittest.TestCase):
    """Only dummy credentials. No native registry writes and no real requests."""
    def test_environment_skips_prompt_and_no_key_reaches_hermes(self):
        import os
        from tests import nvidia_key as keys
        with patch.dict(os.environ,{'NVIDIA_API_KEY':' fixture-process '}), \
                patch.object(keys,'user_value') as user, patch('getpass.getpass') as prompt:
            self.assertEqual(keys.obtain(),'fixture-process')
            user.assert_not_called()
            prompt.assert_not_called()
            self.assertNotIn('NVIDIA_API_KEY',runtime_agent.worker_env('tmp'))

    def test_missing_environment_prompts_only_in_terminal(self):
        import os
        from tests import nvidia_key as keys
        with patch.dict(os.environ,{'NVIDIA_API_KEY':' '}),patch.object(keys,'user_value',return_value=''), \
                patch('getpass.getpass',return_value=' fixture-prompt ') as prompt:
            with patch('os.isatty',return_value=False),self.assertRaises(RuntimeError):
                keys.obtain()
            prompt.assert_not_called()
            with patch('os.isatty',return_value=True):
                self.assertEqual(keys.obtain(),'fixture-prompt')
            prompt.assert_called_once()

    def test_user_environment_opt_in_and_override(self):
        import os, sys
        from unittest.mock import MagicMock
        from tests import nvidia_key as keys
        registry=MagicMock()
        registry.QueryValueEx.return_value=('fixture-user',registry.REG_SZ)
        with patch.dict(os.environ,{'NVIDIA_API_KEY':''}),patch.dict(sys.modules,winreg=registry), \
                patch('getpass.getpass') as prompt:
            self.assertEqual(keys.obtain(),'fixture-user')
            registry.SetValueEx.assert_not_called()
            prompt.assert_not_called()
            keys.save_for_user('fixture-new')
            registry.SetValueEx.assert_called_once_with(registry.OpenKey.return_value.__enter__.return_value,
                                                        'NVIDIA_API_KEY',0,registry.REG_SZ,'fixture-new')
            registry.OpenKey.assert_called_with(registry.HKEY_CURRENT_USER,'Environment',0,registry.KEY_SET_VALUE)
            with self.assertRaises(ValueError) as exc:
                keys.save_for_user('fixture-invalid\nheader')
            self.assertNotIn('fixture-invalid',str(exc.exception))
            self.assertEqual(registry.SetValueEx.call_count,1)
            registry.OpenKey.side_effect=OSError()
            self.assertEqual(keys.configured(),'')

"""Isolation regressions for projected search and private evaluation."""
from unittest import TestCase
from unittest.mock import patch
from tests import acceptance_v2 as audit, test_refactor as fx, workweek
from tests.test_core import stamp
from backend import memory_engine as mem


class ProjectedSearch(TestCase):
    setUp,state,save=fx.Refactor.setUp,fx.Refactor.state,fx.Refactor.save
    accept,read=fx.Refactor.accept,fx.Refactor.read

    def test_hidden_owner_is_not_a_search_seed(self):
        rows=self.state()['rows']
        rows[0]['parent']='n2'
        self.save(rows)
        self.accept(dict(self.owner,valid_from=None))
        def lookup(query,**scope):
            return self.read('memory.search',dict(query=query),**scope)
        for fallback in (False,True):
            with patch.object(mem,'has_fts',wraps=mem.has_fts) as enabled:
                if fallback:
                    enabled.return_value=False
                for scope in ({},{'knownAt':stamp(8)}):
                    for q in ('林工','excluded','[excluded]'):
                        with self.subTest(fallback=fallback,scope=scope,q=q):
                            self.assertEqual(lookup(q,**scope),[])
                    self.assertEqual(lookup('试用',**scope)[0]['id'],'n')
                    self.assertEqual(lookup('林工 试用',**scope),lookup('试用',**scope))

    def test_unrelated_projects_do_not_reorder_candidates(self):
        template=self.state()['rows'][0]
        visible=[dict(template,id=word,body=word) for word in ('cut','weld')]
        def ranking(word):
            self.save(visible+[dict(template,p='海桥',id=str(i),body=word) for i in range(10)])
            return [r['id'] for r in self.read('memory.search',dict(query='cut weld'))]
        before=ranking('cut')
        self.assertEqual(set(before),{'cut','weld'})
        self.assertEqual(before,ranking('weld'))

    def test_timeline_directory_respects_effective_and_known_dates(self):
        import server
        self.accept(self.owner)
        def projects(day,**options):
            args=dict(view='timeline',validOn=day,project='星桥',rev=self.state()['rev'],**options)
            return set(server.dispatch('/journal',args)['projects'])
        self.assertFalse(projects('2026-04-01'))
        self.assertFalse(projects('2026-04-06',knownAt=stamp(7)))
        self.assertEqual(projects('2026-04-06'),{'星桥'})
        self.assertEqual(projects('2026-04-06',baseline='2026-04-08'),{'星桥','海桥'})

    def test_disputed_alias_is_not_an_identity(self):
        rows=self.state()['rows']
        rows[0]['body']='恒温箱别名为Thermostat。'
        rows[1]['body']='恒温箱并非Thermostat。'
        self.save(rows)
        alias=dict(subject='恒温箱',predicate='alias',object='Thermostat',valid_from='2026-04-06')
        old,=self.accept(dict(alias,quote=rows[0]['body']))
        self.clock.return_value=stamp(9)
        counter,=self.accept(dict(alias,valid_from='2026-04-09',refutes=old['id'],
                                  quote=rows[1]['body']),key='n2')
        query=dict(query='Thermostat')
        self.assertTrue(self.read('entity.resolve',query,validOn='2026-04-08'))
        self.assertFalse(self.read('entity.resolve',query))
        for row in self.read('memory.search',query):
            self.assertFalse({'alias','entity','relation'} & row['ranks'].keys())
        self.clock.return_value=stamp(10)
        self.accept(dict(retract=counter['id'],reason='纠错'),key='n2')
        self.assertTrue(self.read('entity.resolve',query))

    def test_future_and_retracted_facts(self):
        future,=self.accept(dict(self.owner,valid_from='2099-04-05'))
        self.assertFalse(self.read('memory.search',dict(query='林工')))
        self.assertTrue(self.read('memory.search',dict(query='林工'),validOn='2099-04-05'))
        self.clock.return_value=stamp(9)
        self.accept(dict(retract=future['id'],reason='录入有误'))
        self.assertFalse(self.read('memory.search',dict(query='林工')))


class ProjectCalendars(TestCase):
    setUp, state, save = fx.Refactor.setUp, fx.Refactor.state, fx.Refactor.save
    read = fx.Refactor.read

    def clocks(self):
        import server
        from backend import facts
        from datetime import datetime
        self.config['PROJECT_TIMEZONES'] = {'East':'+14:00', 'West':'-12:00'}
        fixed = datetime.fromisoformat('2026-04-08T10:30:00+00:00')
        calendar = facts.project_day
        def project_day(opt, project, instant=None):
            return calendar(opt, project, fixed) if project else '2026-04-08'
        clock = patch.object(facts, 'project_day', side_effect=project_day)
        clock.start()
        self.addCleanup(clock.stop)
        rows = [
            dict(id='e', p='East', day='2026-04-07', title='东侧', body='林岚接手。白榆简称 Elm。'),
            dict(id='w', p='West', day='2026-04-07', title='西侧', body='周平值班。郑南接手。'),
            dict(id='hit', p='East', day='2026-04-09', title='白榆校准', body='待办：核对东侧'),
            dict(id='next', p='West', day='2026-04-08', title='明日记录', body='待办：核对西侧')]
        self.save(rows)
        def register(row, *changes):
            server.dispatch('/facts', dict(project=row['p'], id=row['id'], rev=self.state()['rev'],
                                            changes=list(changes), confirm=True))
        register(rows[0], dict(subject='East', predicate='owner', object='林岚',
                               valid_from='2026-04-09', quote='林岚接手'),
                 dict(subject='白榆', predicate='alias', object='Elm',
                      valid_from='2026-04-09', quote='白榆简称 Elm'))
        register(rows[1], dict(subject='West', predicate='owner', object='周平',
                               valid_from='2026-04-07', valid_to='2026-04-08', quote='周平值班'),
                 dict(subject='West', predicate='owner', object='郑南',
                      valid_from='2026-04-08', quote='郑南接手'))

    def test_all_projects_agree_with_scoped_reads(self):
        self.clocks()
        for bounds in ({}, dict(knownAt=stamp(8))):
            def read(tool, **args):
                return self.read(tool, args, project=None, **bounds)
            with self.subTest(bounds=bounds):
                self.assertEqual({f['object'] for f in read('timeline.query')}, {'林岚','周平','Elm'})
                self.assertEqual(read('entity.resolve',query='林岚')[0]['project'], 'East')
                self.assertFalse(read('entity.resolve',query='郑南'))
                self.assertEqual([r['id'] for r in read('memory.search',query='Elm calibration')], ['hit'])
                self.assertEqual([r['id'] for r in read('task.list')], ['hit'])
                self.assertFalse(read('evidence.get',id='next'))
                self.assertFalse(read('memory.search',query='郑南'))
                self.assertEqual([r['valid_from'] for r in read('revision.history',id='w')], ['2026-04-07'])
                self.assertEqual({f['object'] for f in read('state.compare',day='2026-04-06')['added']},
                                 {'林岚','周平','Elm'})
        self.assertFalse(self.read(project=None, knownAt=stamp(7)))
        self.assertEqual([f['object'] for f in self.read(project=None, validOn='2026-04-08',
                                                         knownAt=stamp(8))], ['郑南'])

    def test_comparison_cannot_reintroduce_future_rows(self):
        self.clocks()
        for ids in (None, ['w'], ['next']):
            scope = {} if ids is None else dict(ids=ids)
            with self.subTest(ids=ids), self.assertRaisesRegex(ValueError,'Outside effective time'):
                self.read('state.compare', dict(day='2026-04-08'), project=None, **scope)
        self.assertEqual(self.read('state.compare', dict(day='2026-04-09'), project=None, ids=['e']),
                         dict(added=[], removed=[]))

    def test_current_comparison_cannot_backfill_from_a_future_original(self):
        import server
        self.clocks()
        server.dispatch('/facts', dict(project='West', id='next', rev=self.state()['rev'], confirm=True,
            changes=[dict(subject='West',predicate='task',object='核对西侧',
                          quote='核对西侧', valid_from='2026-04-06')]))
        for bounds in ({}, dict(knownAt=stamp(8))):
            delta = self.read('state.compare', dict(day='2026-04-07'), project=None, ids=['next'], **bounds)
            self.assertEqual(delta, dict(added=[], removed=[]))
            backfill, = self.read(project=None, ids=['next'], validOn='2026-04-07', **bounds)
            self.assertEqual(backfill['object'], '核对西侧')

    def test_revision_uses_the_same_prerequisites_as_the_timeline(self):
        import server
        self.clocks()
        def accept(key, **fields):
            return server.dispatch('/facts', dict(project='West', id=key, rev=self.state()['rev'],
                confirm=True, changes=[dict(subject='West', valid_from='2026-04-06', **fields)]))['changes'][0]
        future = accept('next', predicate='task', object='核对西侧', quote='核对西侧')
        dependent = accept('w', predicate='phase', object='值班', quote='周平值班',
                           supportGroups=[[future['id']]])
        for bounds in ({}, dict(knownAt=stamp(8))):
            revisions = self.read('revision.history', dict(id='w'), project=None, **bounds)
            self.assertEqual(next(r['status'] for r in revisions if r['id']==dependent['id']), 'Blocked')
            self.assertNotIn(dependent['id'], {f['id'] for f in self.read(project=None, **bounds)})

    def test_ontology_uses_requested_day_not_wall_clock(self):
        import server
        self.clocks()
        graph = server.dispatch('/ontology', dict(project='West',day='2026-04-08'))
        self.assertIn('郑南',str(graph))
        self.assertNotIn('周平',str(graph))


class TraceScope(TestCase):
    def grade(self,task,row,extra=()):
        output=dict(runtime='Hermes Agent',delivery='answered',audit=[dict(valid=True)],
                    items=[dict(text=row['body'],refs=[dict(id=row['id'],quote=row['body'])])])
        trail=[dict(event='begin',tag=task['tag'],question=task['question']),
               dict(event='request',attempt=1),
               dict(event='response',attempt=1,choices=[dict(content=row['body'])]),
               *extra,dict(event='verify',visible=[row]),dict(event='result',value=output),
               dict(event='complete',executed=True,requests=1)]
        votes=[dict(reviewer=n,labels=['answer'],supported=[True]) for n in ('A','B')]
        return audit.trace_status(task,{'answer':[[row['id']]]},trail,votes)

    def test_known_and_valid_boundaries(self):
        early,late,mixed=workweek.scenarios()[0][:3]
        self.assertEqual(self.grade(early,early['records'][-1]),'scope_error')
        row=late['records'][-1]
        self.assertEqual(self.grade(late,row),'passed')
        self.assertEqual(self.grade(dict(late,valid='2026-02-05'),row),'scope_error')
        self.assertEqual(self.grade(mixed,mixed['records'][-1]),'scope_error')
        self.assertEqual(self.grade(dict(late,cutoff='2026-02-13'),row),'passed')

    def test_unused_tool_and_initial_inputs(self):
        task=workweek.scenarios()[0][0]
        good,bad=task['records'][0],task['records'][-1]
        def exposed(value):
            return self.grade(task,good,[dict(event='tool',name='look_up',value=value)])
        for rows in ([bad],[dict(good,p='other')],[dict(good,body='invented')]):
            self.assertEqual(exposed(rows),'scope_error')
            self.assertEqual(exposed(dict(records=rows)),'scope_error')
            self.assertEqual(exposed(dict(status='empty',contextRecords=rows)),'scope_error')
            self.assertEqual(self.grade(task,good,[dict(event='input',payload=dict(records=rows))]),'scope_error')
        self.assertEqual(exposed(dict(records=[good],scope=dict(project='other'))),'scope_error')
        self.assertEqual(exposed(dict(records=[],contextRecords=[good])),'passed')
        self.assertEqual(exposed([good]),'passed')
        self.assertEqual(exposed(dict(records=[dict(good,citation=dict(id=bad['id'],quote=bad['body']))])),'scope_error')

    def test_synthesis_claim_ids_are_local_ordinals(self):
        import json
        task=workweek.scenarios()[0][0]
        del task['cutoff']
        row=task['records'][0]
        sample=dict(quote=row['body'],day=row['day'])
        claim=dict(id=0,batches=[1],project=task['project'],text=row['body'],samples=[sample])
        def grade(value):
            return self.grade(task,row,[dict(event='input',payload=json.dumps(value))])
        self.assertEqual(grade([claim]),'passed')
        self.assertEqual(grade(dict(records=[row])),'passed')
        self.assertEqual(grade([dict(claim,project='elsewhere')]),'scope_error')
        for x in (dict(sample,day='1999-01-01'),dict(sample,quote='invented')):
            self.assertEqual(grade([dict(claim,samples=[x])]),'scope_error')

    def test_ineligible_key_is_rejected_before_execution(self):
        task=dict(workweek.scenarios()[0][0],split='blind',chain='one')
        keys=[dict(reviewer=n,labels={task['tag']:{'answer':[[task['records'][-1]['id']]]}}) for n in ('A','B')]
        with self.assertRaises(ValueError):
            audit.consensus([task],keys)

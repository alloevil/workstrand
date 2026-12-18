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

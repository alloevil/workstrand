"""Synthetic journal → extraction → reviewed task state → current Wiki edition."""
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import server as s
from backend import facts, runtime_agent, work_memory
from tests.test_desk import wait_result
from workstrand import analyze


class JournalWikiFlow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.config = dict(AUTO_RECHECK_TASKS=True, AUTO_WIKI=True, SEMANTIC_FUSION=False,
                           MODEL_URL='http://localhost', MODEL_NAME='fixture')
        self.generations, self.extractions = [], []
        self.plan = dict(id='plan', day='2025-06-01', p='Pine', title='明天提交审图报告',
                         body='', captureMode='semantic')
        self.first = dict(self.plan, id='first', day='2025-06-02', title='审图报告已提交')
        self.last = dict(self.plan, id='last', day='2025-06-03', title='最终确认已提交审图报告')
        for ctx in (patch.object(s, 'DATA', Path(tmp.name)), patch.object(s, 'AUTO', True),
                    patch.object(s, 'opt', self.config.get), patch.object(s, 'WIKI', threading.Event()),
                    patch.object(s, 'SIGNAL', threading.Event()),
                    patch.object(runtime_agent, 'run_hermes', side_effect=self.respond)):
            ctx.start()
            self.addCleanup(ctx.stop)
        s.setup()

    def respond(self, server, instruction, payload, tools, invoke):
        if tools:
            self.generations.append(payload)
            first, *others = payload['records']
            opened, = invoke('open_record', dict(id=first['id']))
            claims = []
            for row in [opened, *others]:
                claims.append(dict(text=row['title'], refs=[dict(id=row['id'], quote=row['title'])]))
            return s.dump(dict(items=claims))
        req = json.loads(payload)
        if 'claims' in req:
            return s.dump(dict(verdicts=[dict(index=c['index'], verdict='supported') for c in req['claims']]))
        self.extractions.append(req)
        text = req['record'].strip()
        if text == 'unavailable':
            raise TimeoutError()
        is_plan = text == self.plan['title']
        changes = []
        if text in (self.first['title'], self.last['title']) and req['tasks']:
            task = next((t for t in req['tasks'] if t['quote']==self.plan['title']), None)
            if task and not task['done']:
                changes.append(dict(workId=task['workId'], action='completed', quote=text))
        return s.dump(dict(summary=text, todo=[text] if is_plan else [], taskUpdates=changes))

    def save(self, rows):
        with s.db() as c:
            rev = s.state(c)['rev']
        return s.dispatch('/save', dict(rows=rows, rev=rev))

    def drain(self):
        # Run the saved work without another setup(), which would requeue drafts.
        s.WIKI.clear()
        stop = threading.Event()
        thread = threading.Thread(target=s.worker, args=(stop,), daemon=True)
        thread.start()
        try:
            result = wait_result()
            if result['failed']:
                self.assertTrue(s.WIKI.wait(2))
            return result
        finally:
            stop.set()
            s.SIGNAL.set()
            thread.join(5)
            self.assertFalse(thread.is_alive())

    def publish(self, project='Pine'):
        self.assertTrue(s.intel.wiki_once(s))
        result = s.dispatch('/editions', dict(project=project))
        self.assertEqual(result['status'], 'ready')
        self.assertTrue(result['pages'][0]['current'])
        return result['pages']


    def test_condition_is_not_a_commitment_even_if_both_models_drop_it(self):
        decision='确定由乔宁负责发布。'
        actual='采购方案已经确定。'
        conditional='若合规通过，'+decision
        note=dict(self.plan,title='发布安排',body=conditional+actual)
        def respond(server,instruction,payload,tools,invoke):
            if tools:
                row,=payload['records']
                return s.dump(dict(items=[dict(text=q,refs=[dict(id=row['id'],quote=q)])
                                          for q in [decision,actual]]))
            if 'claims' in json.loads(payload):
                return self.respond(server,instruction,payload,tools,invoke)
            return s.dump(dict(summary=decision,decision=[decision,actual],people=['乔宁']))

        with patch.object(runtime_agent,'run_hermes',side_effect=respond):
            for body,expected in [(conditional+actual,[actual]),(decision+actual,[decision,actual]),
                                  (conditional+actual,[actual])]:
                with self.subTest(body=body):
                    self.save([dict(note,body=body)])
                    snapshot=self.drain()
                    with s.db() as c:
                        saved=s.state(c)['rows'][0]
                    self.assertEqual(saved['body'],body)
                    self.assertCountEqual(saved['knowledge']['decision'],expected)
                    if body.startswith('若'):
                        self.assertNotEqual(saved['knowledge']['summary'],decision)
                    page=self.publish()[0]
                    self.assertCountEqual([i['text'] for i in page['items']],expected)




    def test_a_withdrawn_heading_limits_the_saved_extraction_after_edits(self):
        body='确定由林工负责准备验收。'
        def response(server,instruction,payload,tools,invoke):
            return s.dump(dict(summary=body,decision=[body],people=['林工']))
        with patch.object(runtime_agent,'run_hermes',side_effect=response):
            for title,expected in [('已撤销的通知',[]),('验收通知',[body]),('调度草案',[])]:
                with self.subTest(title=title):
                    self.save([dict(self.plan,title=title,body=body)])
                    self.drain()
                    with s.db() as c:
                        row,=s.state(c)['rows']
                        stored=json.loads(c.execute('SELECT ai FROM notes WHERE id=?',(row['id'],)).fetchone()[0])
                    self.assertEqual(row['body'],body)
                    for knowledge in (stored,row['knowledge']):
                        self.assertEqual(knowledge['decision'],expected)
                        self.assertEqual(knowledge['people'],['林工'])
                        if not expected:
                            self.assertIn(title,knowledge['summary'])

    def test_automatic_wiki_submits_the_complete_context_for_review(self):
        conclusion='确定由何工负责发布。'
        for source in ['若财务确认，'+conclusion,conclusion+'随后撤销。']:
            note=dict(self.plan,title='发布日程',body=source)
            submitted=[]
            def respond(server,instruction,payload,tools,invoke):
                if tools:
                    return s.dump(dict(items=[dict(text=conclusion,refs=[dict(id=note['id'],quote=conclusion)])]))
                data=json.loads(payload)
                if 'claims' in data:
                    submitted.append(data['claims'])
                    return self.respond(server,instruction,payload,tools,invoke)
                return s.dump(dict(summary=conclusion,decision=[conclusion]))
            with self.subTest(source=source),patch.object(runtime_agent,'run_hermes',side_effect=respond):
                self.save([dict(note)])
                self.drain()
                self.assertTrue(s.intel.wiki_once(s))
                self.assertEqual(len(submitted),1)
                self.assertEqual(submitted[0][0]['text'],source)
                ref=dict(id=note['id'],quote=source)
                self.assertEqual(submitted[0][0]['refs'],[ref])
                result=s.dispatch('/editions',dict(project='Pine'))
                self.assertEqual(result['pages'][0]['items'][0]['text'],source)


    def test_missing_premise_is_restored_before_review_even_with_a_longer_reference(self):
        original='运输由管工负责，前提是财务签字。'
        for excerpt in ['运输由管工负责',original]:
            with self.subTest(excerpt=excerpt):
                draft=dict(items=[dict(text='运输由管工负责。',refs=[dict(id='x',quote=excerpt)])],omitted=0)
                from backend import qualifications
                qualifications.restore_literal(draft,{'x':dict(title='',body=original)})
                self.assertEqual(draft['items'][0],dict(text=original,refs=[dict(id='x',quote=original)]))
        # A generated sentence using a different subject still cannot be substituted.
        draft=dict(items=[dict(text='复核由管工负责。',refs=[dict(id='x',quote=original)])],omitted=0)
        qualifications.restore_literal(draft,{'x':dict(title='',body=original)})
        self.assertEqual(draft['items'][0]['text'],'复核由管工负责。')

    def test_a_rescinded_decision_cannot_be_revived_by_trimming_the_record(self):
        decision='确定由何工负责复核。'
        withdrawn='由于人员调整，撤销上述决定。'
        other='财务方案确定。'
        for body,expected in [
            (decision+withdrawn+other,[other]),
            (decision+'后来撤销。'+other,[other]),
            (decision+'因为排期变化，决定已取消。'+other,[other]),
            (decision+'人员名单已取消，负责人和日期不再有效。'+other,[other]),
            (decision+'撤销上述决定，待重新安排。'+other,[other]),
            (decision+'如有冲突，撤销上述决定。'+other,[decision,other]),
            (decision+'运输安排已经取消。'+other,[decision,other]),
            (decision+'未撤销上述决定。'+other,[decision,other])]:
            with self.subTest(body=body):
                note=dict(self.plan,title='',body=body)
                with patch.object(s,'chat',return_value=s.dump(dict(summary=decision,decision=[decision,other]))):
                    k=s.extract(note)
                self.assertEqual(k['decision'],expected)
                for claim in [decision,other]:
                    item=dict(text=claim,refs=[dict(id=note['id'],quote=claim)])
                    verdict=s.dump(dict(verdicts=[dict(index=0,verdict='supported')]))
                    with patch.object(s,'chat',return_value=verdict):
                        result=s.intel.review(s,s.dump(dict(items=[item])),[note])
                    self.assertEqual(bool(result['items']),claim in expected)

    def test_task_update_cannot_quote_only_a_conditional_consequence(self):
        action='已提交审图报告'
        with patch.object(s,'chat',return_value=s.dump(dict(
                summary=action,taskUpdates=[dict(workId='p',action='completed',quote=action)]))):
            tasks=[dict(workId='p',version=1,done=False)]
            for body in ['如果拿到签字，已提交审图报告。','已提交审图报告，前提是拿到签字。']:
                self.assertFalse(s.extract(dict(self.plan,title='',body=body),tasks).get('taskUpdates'))
            self.assertTrue(s.extract(dict(self.plan,title='',body='已提交审图报告。'),tasks)['taskUpdates'])

    def test_multiple_reviewed_items_still_reach_wiki_fusion(self):
        self.config['SEMANTIC_FUSION'] = True
        self.save([self.plan,self.first])
        self.drain()
        def retain(server, items, origins, records, cache):
            self.assertTrue(cache)
            return items,dict(status='ok',merged=0,conflicts=0)
        with patch.object(s.intel.fusion,'reconcile',side_effect=retain) as reconcile:
            page, = self.publish()
        reconcile.assert_called_once()
        self.assertEqual(len(page['items']),2)

    def test_mismatched_or_unreadable_wiki_fragments_are_rebuilt(self):
        self.save([self.plan])
        self.drain()
        page, = self.publish()
        expected = page['items']
        for broken in ('substituted','malformed'):
            with self.subTest(broken=broken):
                with s.db() as c:
                    raw, = c.execute('SELECT payload FROM fragments').fetchone()
                    block = json.loads(raw)
                    block['items'][0]['text'] = '任务已取消。'
                    c.execute('UPDATE fragments SET payload=?',(s.dump(block) if broken=='substituted' else '{',))
                    c.execute("UPDATE jobs SET status='pending'")
                calls = len(self.generations)
                pages = self.publish()
                self.assertEqual(pages[0]['items'],expected)
                self.assertEqual(len(self.generations),calls+1)
                self.assertEqual(pages[-1]['items'],expected)

    def test_restart_repairs_only_the_wiki_with_an_invalid_legacy_pair(self):
        other = dict(self.plan,id='elsewhere',p='West',title='独立记录')
        body = '端板厚度为4毫米，盖板厚度为8毫米。'
        self.save([dict(self.plan,title='来料复核',body=body),other])
        self.drain()
        wrong = dict(text='端板厚度为8毫米。',refs=[dict(id='plan',quote=body)])
        with patch.object(s.intel,'_measurement_mismatch',return_value=False):
            def old_generate(server,instruction,payload):
                if payload['scope']=='Pine':
                    return s.dump(dict(items=[wrong]))
                return self.respond(server,instruction,payload,True,
                                    lambda *args: payload['records'])
            with patch.object(s.intel,'generate',side_effect=old_generate):
                self.assertTrue(s.intel.wiki_once(s))
                self.assertTrue(s.intel.wiki_once(s))
            old, = s.dispatch('/editions',dict(project='Pine'))['pages']
            self.assertEqual(old['items'][0]['text'],wrong['text'])
        s.setup()
        self.assertEqual(s.dispatch('/editions',dict(project='West'))['status'],'ready')
        before = s.dispatch('/editions',dict(project='Pine'))
        self.assertFalse(before['pages'][0]['current'])
        self.assertEqual(before['status'],'pending')
        current, history = self.publish()
        self.assertEqual(history['items'],old['items'])
        self.assertFalse(history['current'])
        self.assertNotIn(wrong['text'],str(current['items']))
        self.assertFalse(s.intel.wiki_once(s))

    def test_reviewed_wiki_cannot_reassign_an_explicit_measurement(self):
        body = '阀芯长度为12毫米，阀套长度为25毫米。'
        self.save([dict(self.plan, title='来料复核', body=body)])
        self.assertEqual(self.drain()['failed'], 0)
        claims = [dict(text=t,refs=[dict(id='plan',quote=body)]) for t in
                  ('阀芯长度为25毫米。','阀套长度为25毫米。')]
        # Even if the model approves both, only the supported pair can persist.
        with patch.object(s.intel,'generate',return_value=s.dump(dict(items=claims))):
            page, = self.publish()
        self.assertEqual([item['text'] for item in page['items']], ['阀套长度为25毫米。'])
        self.assertEqual(page['omitted'],1)
        with s.db() as c:
            saved = [json.loads(row[0]) for row in c.execute('SELECT payload FROM fragments')]
        self.assertEqual([[i['text'] for i in x['items']] for x in saved],[['阀套长度为25毫米。']])

    def test_project_drafts_wait_for_extraction_but_unrelated_projects_can_publish(self):
        independent = dict(self.plan, id='other', p='Spruce', title='独立资料', knowledge=dict(summary='ok'))
        saved = self.save([self.plan, self.first, independent])
        self.assertEqual(saved['pending'], 2)
        self.publish('Spruce')
        self.assertFalse(s.intel.wiki_once(s))
        self.assertNotIn('Pine', str(self.generations))
        result = self.drain()
        self.assertEqual(result['failed'], 0)
        self.assertTrue(analyze(result['rows'], 'Pine', '2025-06-03')['tasks'][0]['done'])
        page, = self.publish()
        self.assertEqual(set(page['sources']), {'plan', 'first'})
        self.assertFalse(s.intel.wiki_once(s))
        plan = next(r for r in self.generations[-1]['records'] if r['id']=='plan')
        self.assertEqual(plan['workStates'][self.plan['title']]['note'], 'first')
        self.assertEqual(plan['closed'], [self.plan['title']])

    def test_extraction_failure_releases_draft_and_preserves_original(self):
        self.save([dict(self.plan, title='unavailable')])
        self.assertFalse(s.intel.wiki_once(s))
        result = self.drain()
        self.assertEqual(result['failed'], 1)
        self.assertEqual(result['rows'][0]['title'], 'unavailable')
        page, = self.publish()
        self.assertEqual(page['extraction'], dict(partial=True, records={
            'plan': dict(version=1, status='failed')}))
        self.assertNotIn('extraction', str(self.generations))

    def test_retry_replaces_only_the_affected_draft_even_when_the_text_is_unchanged(self):
        other = dict(self.plan, id='other', p='Spruce', knowledge=dict(summary='provided'))
        self.save([dict(self.plan, title='unavailable'), other])
        other_page, = self.publish('Spruce')
        state = self.drain()
        old, = self.publish()
        # The original and its Wiki projection stay byte-for-byte identical.
        # A completed extraction still needs its own immutable processing state.
        s.setup()
        self.assertFalse(s.intel.wiki_once(s))
        queued = s.dispatch('/retry', dict(rev=state['rev']))
        self.assertEqual(queued['pending'], 1)
        pending = s.dispatch('/editions', dict(project='Pine'))
        self.assertEqual(pending['status'], 'pending')
        self.assertFalse(pending['pages'][0]['editable'])
        self.assertIsNone(s.dispatch('/edition-review', dict(
            project='Pine', edition=old['id'], group=0, action='merge', head=0, reason='review')))
        self.assertFalse(s.intel.wiki_once(s))
        with patch.object(s, 'extract', return_value=dict(summary='recovered')) as extract:
            self.assertEqual(self.drain()['failed'], 0)
            extract.assert_called_once()
        new, previous = self.publish()
        self.assertEqual(previous['id'], old['id'])
        self.assertFalse(previous['current'])
        self.assertTrue(previous['extraction']['partial'])
        self.assertEqual(new['extraction'], dict(partial=False, records={
            'plan': dict(version=1, status='ok')}))
        self.assertEqual(other_page['extraction']['records'], {'other':dict(version=1,status='provided')})
        self.assertFalse(s.intel.wiki_once(s))
        self.assertEqual(s.dispatch('/editions', dict(project='Spruce'))['pages'], [other_page])

    def test_retry_while_summarizing_cannot_publish_the_failed_snapshot(self):
        self.save([dict(self.plan, title='unavailable')])
        state = self.drain()
        summarize = s.intel.summarize
        def interrupted(*args, **kwargs):
            page = summarize(*args, **kwargs)
            s.dispatch('/retry', dict(rev=state['rev']))
            return page
        with patch.object(s.intel, 'summarize', side_effect=interrupted):
            self.assertTrue(s.intel.wiki_once(s))
        self.assertEqual(s.dispatch('/editions', dict(project='Pine')), dict(status='pending',pages=[]))
        with patch.object(s, 'extract', return_value=dict(summary='recovered')):
            self.drain()
        page, = self.publish()
        self.assertFalse(page['extraction']['partial'])

    def test_retry_while_wiki_is_off_refreshes_status_on_restart(self):
        self.save([dict(self.plan, title='unavailable')])
        state = self.drain()
        self.publish()
        self.config['AUTO_WIKI'] = False
        s.dispatch('/retry', dict(rev=state['rev']))
        with patch.object(s, 'extract', return_value=dict(summary='recovered')):
            self.assertEqual(self.drain()['failed'], 0)
        self.config['AUTO_WIKI'] = True
        s.setup()
        self.assertEqual(s.dispatch('/editions', dict(project='Pine'))['status'], 'pending')
        new, old = self.publish()
        self.assertTrue(old['extraction']['partial'])
        self.assertFalse(new['extraction']['partial'])

    def test_task_limit_and_oversized_notes_are_not_successful_extractions(self):
        self.save([self.plan, dict(self.first, body='x' * 15000)])
        with patch.object(s, 'task_batch', return_value=([], True)):
            self.drain()
        page, = self.publish()
        self.assertEqual(page['extraction'], dict(partial=True, records={
            'plan': dict(version=1, status='task_limit'),
            'first': dict(version=1, status='too_long')}))

    def test_failed_input_history_excludes_moved_and_future_records(self):
        future = dict(self.plan, id='future', day='2099-01-01', title='unavailable')
        self.save([dict(self.plan, title='unavailable'), self.first, future])
        state = self.drain()
        page, = self.publish()
        self.assertEqual(set(page['extraction']['records']), {'plan','first'})
        state['rows'][0]['p'] = 'Spruce'
        self.save(state['rows'])
        historical, = s.dispatch('/editions', dict(project='Pine'))['pages']
        self.assertEqual(set(historical['extraction']['records']), {'first'})
        self.assertTrue(historical['extraction']['partial'])

    def test_removing_first_completion_rechecks_later_evidence_before_refresh(self):
        self.save([self.plan, self.first, self.last])
        rows = self.drain()['rows']
        self.assertNotIn('taskUpdates', rows[-1]['knowledge'])
        before, = self.publish()
        self.extractions.clear()
        self.save([rows[0], rows[-1]])
        result = self.drain()
        self.assertEqual(result['failed'], 0)
        task, = analyze(result['rows'], 'Pine', '2025-06-03')['tasks']
        self.assertTrue(task['done'])
        self.assertEqual([req['record'].strip() for req in self.extractions], [self.last['title']]*2)
        after, old = self.publish()
        self.assertEqual(old['id'], before['id'])
        self.assertFalse(old['current'])
        self.assertEqual(set(after['sources']), {'plan', 'last'})
        plan = next(r for r in self.generations[-1]['records'] if r['id']=='plan')
        self.assertEqual(plan['workStates'][self.plan['title']]['note'], 'last')

    def test_moving_duplicate_plan_rechecks_the_old_project_without_crossing_scopes(self):
        duplicate = dict(self.plan, id='duplicate')
        self.save([self.plan, duplicate, self.first])
        rows = self.drain()['rows']
        self.assertNotIn('taskUpdates', rows[-1]['knowledge'])
        rows[1]['p'] = 'Spruce'
        self.extractions.clear()
        self.save(rows)
        result = self.drain()
        self.assertEqual(result['failed'], 0)
        self.assertTrue(analyze(result['rows'], 'Pine', '2025-06-03')['tasks'][0]['done'])
        self.assertFalse(analyze(result['rows'], 'Spruce', '2025-06-03')['tasks'][0]['done'])
        moved, proposal, review = self.extractions
        self.assertEqual((moved['project'], moved['tasks']), ('Spruce', []))
        for req in (proposal, review):
            self.assertEqual(req['project'], 'Pine')
            task, = req['tasks']
            self.assertTrue(task['workId'].startswith('plan:'))

    def test_deletion_does_not_resubmit_without_opt_in(self):
        self.config['AUTO_RECHECK_TASKS'] = False
        self.save([self.plan, self.first, self.last])
        rows = self.drain()['rows']
        self.extractions.clear()
        saved = self.save([rows[0], rows[-1]])
        self.assertEqual(saved['pending'], 0)
        self.assertFalse(analyze(saved['rows'], 'Pine', '2025-06-03')['tasks'][0]['done'])
        self.publish()
        self.assertFalse(self.extractions)

    def test_wiki_only_restart_does_not_wait_for_disabled_extractor(self):
        self.assertEqual(self.save([self.plan])['pending'], 1)
        with patch.object(s, 'AUTO', False):
            s.setup()
            page, = self.publish()
            self.assertTrue(page['extraction']['partial'])
            self.assertEqual(page['extraction']['records']['plan']['status'], 'pending')
        self.assertFalse(self.extractions)

    def test_wiki_lookup_uses_the_project_day_pinned_at_question_time(self):
        def calendar(opt, project):
            return '2025-06-01' if project == 'Pine' else '2025-05-31'

        with patch.object(facts, 'project_day', side_effect=calendar):
            self.save([self.plan])
            state = self.drain()
            self.publish()
            session = work_memory.EvidenceSession(s, work_memory.Scope.parse({}), state['rev'])
        with patch.object(facts, 'project_day', return_value='2025-05-31') as clock:
            self.assertEqual([r['id'] for r in session.wiki('审图报告')], ['plan'])
            clock.assert_not_called()

    def test_unfiling_an_oversized_edit_releases_later_confirmation_in_the_old_project(self):
        self.config['AUTO_WIKI'] = False
        self.save([self.plan, self.first, self.last])
        rows = self.drain()['rows']
        self.extractions.clear()
        rows[1].update(p='', body='私' * 15000)
        self.save(rows)
        result = self.drain()
        self.assertEqual(result['tooLongIds'], ['first'])
        self.assertTrue(analyze(result['rows'], 'Pine', '2025-06-03')['tasks'][0]['done'])
        self.assertEqual([req['record'].strip() for req in self.extractions], [self.last['title']]*2)

    def test_deleting_an_unrelated_plan_does_not_resubmit_surviving_notes(self):
        other = dict(self.plan, id='other', title='待办：清点物资')
        self.save([self.plan, other, self.first])
        state = self.drain()
        self.assertEqual(state['failed'], 0)
        rows = state['rows']
        self.extractions.clear()
        saved = self.save([rows[0], rows[-1]])
        self.assertEqual(saved['pending'], 0)
        self.assertFalse(self.extractions)

    def test_correcting_only_the_time_rechecks_the_newly_later_note(self):
        self.config['AUTO_WIKI'] = False
        plan = dict(self.plan, day=self.first['day'], time='11:00')
        self.save([plan, dict(self.first, time='10:00'), dict(plan, id='unfiled', p='')])
        rows = self.drain()['rows']
        self.assertNotIn('taskUpdates', rows[1]['knowledge'])
        # Removing an unassigned copy cannot trigger another project's review.
        self.extractions.clear()
        self.assertEqual(self.save(rows[:2])['pending'], 0)
        rows[0]['time'] = '09:00'
        self.assertEqual(self.save(rows[:2])['pending'], 1)
        result = self.drain()
        self.assertEqual(result['failed'], 0)
        self.assertEqual([req['record'].strip() for req in self.extractions], [self.first['title']]*2)
        task, = analyze(result['rows'], 'Pine', self.first['day'])['tasks']
        self.assertTrue(task['done'])

    def test_deletion_releases_a_review_previously_over_the_task_limit(self):
        self.config['AUTO_WIKI'] = False
        old = [dict(self.plan, id=f'm{i}', title=f'待办：检查第{i}页', knowledge=dict(summary='ok'))
               for i in range(79)]
        extra = dict(self.plan, id='extra', title='待办：清点物资')
        self.save([self.plan, *old, self.first, extra])
        blocked = self.drain()
        self.assertEqual(blocked['taskLimitIds'], ['first'])
        self.extractions.clear()
        self.save(blocked['rows'][:-1])
        after = self.drain()
        self.assertEqual(after['taskLimitIds'], [])
        self.assertEqual(after['failed'], 0)
        self.assertEqual([len(req['tasks']) for req in self.extractions], [80, 80])
        self.assertIn('taskUpdates', after['rows'][-1]['knowledge'])

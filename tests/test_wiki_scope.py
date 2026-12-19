"""Inspect synthetic Wiki inputs at the transport boundary, including tool reads."""
import json
from datetime import date
from unittest import TestCase
from unittest.mock import patch

import server as s
from backend import facts, intelligence as ai, runtime_agent, work_memory
from tests import test_refactor as fixtures
from tests.test_core import stamp


class WikiScope(TestCase):
    state, save, accept = fixtures.Refactor.state, fixtures.Refactor.save, fixtures.Refactor.accept

    def setUp(self):
        fixtures.Refactor.setUp(self)
        self.config.update(AUTO_WIKI='true', MODEL_NAME='fixture', MODEL_URL='http://local',
                           SEMANTIC_FUSION='false')
        self.inputs, self.reviews = [], []
        for ctx in (patch.object(facts, 'project_day', return_value='2026-04-10'),
                    patch.object(runtime_agent, 'run_hermes', side_effect=self.read_inputs),
                    patch.object(s, 'chat', side_effect=self.review_inputs)):
            ctx.start()
            self.addCleanup(ctx.stop)
        row = self.state()['rows'][0]
        self.visible = '夹具已送达'
        self.save([dict(row, body=row['body'] + self.visible + '。')])

    def read_inputs(self, server, instruction, payload, tools, invoke):
        opened = [r for item in payload['records'] for r in invoke('open_record', dict(id=item['id']))]
        self.inputs.append((payload, opened))
        return json.dumps(dict(items=[dict(text=self.visible, refs=[dict(id=opened[0]['id'], quote=self.visible)])]))

    def review_inputs(self, instruction, payload):
        self.reviews.append(json.loads(payload)['records'])
        return '{"verdicts":[{"index":0,"verdict":"supported"}]}'

    def check_inputs(self, *, owner=False, phase=False):
        self.assertTrue(self.inputs)
        self.assertTrue(self.reviews)
        for channel in (*zip(*self.inputs), self.reviews):
            self.assertIn(self.visible, str(channel))
            self.assertEqual('林工' in str(channel), owner)
            self.assertEqual('试用' in str(channel), phase)
        self.inputs.clear()
        self.reviews.clear()

    def publish(self):
        self.assertTrue(ai.wiki_once(s))
        self.assertFalse(ai.wiki_once(s))
        versions = ai.editions(s, '星桥')
        self.assertEqual(versions['status'], 'ready')
        current = versions['pages'][0]
        self.assertTrue(current['current'])
        self.assertIn(self.visible, [item['text'] for item in current['items']])
        return current

    def manual(self, *ids):
        return ai.synthesize(s, dict(ids=list(ids), mode='topic', rev=self.state()['rev']))

    def check_hidden_owner(self, **dates):
        _, phase = self.accept(dict(self.owner, **dates), self.phase)
        page = self.publish()
        self.check_inputs()
        self.assertEqual([i['factId'] for i in page['items'] if 'factId' in i], [phase['id']])
        self.assertNotIn('林工', str(page['items']))
        self.manual('n')
        self.check_inputs(phase=True)

    def test_undated(self):
        self.check_hidden_owner(valid_from=None)

    def test_refresh_only_the_expired_project_without_editing_history(self):
        with patch.object(facts, 'project_day', return_value='2026-04-09') as calendar:
            self.accept(dict(self.owner,valid_to='2026-04-10'),self.phase)
            first = self.publish()
            self.assertIn('林工',str(first['items']))
            self.inputs.clear()
            self.reviews.clear()
            request = dict(project='星桥',rev=self.state()['rev'])
            with s.db() as c:
                c.execute("INSERT INTO jobs VALUES('远山','other','failed')")
            calendar.return_value = '2026-04-10'
            stale = s.dispatch('/editions',dict(project='星桥'))
            self.assertEqual(stale['status'],'stale')
            self.assertFalse(stale['pages'][0]['editable'])
            self.assertFalse(ai.wiki_once(s))
            self.assertFalse(self.inputs or self.reviews)
            self.assertIsNone(s.dispatch('/retry-wiki',dict(request,rev=request['rev']-1)))
            for invalid in (dict(project='星桥'),dict(request,project=''),dict(request,project=None),
                            dict(request,project=['星桥']),dict(request,project='不存在'),dict(request,other=True)):
                with self.assertRaises(ValueError):
                    s.dispatch('/retry-wiki',invalid)
            self.assertTrue(s.dispatch('/retry-wiki',request)['ok'])
            self.assertEqual(ai.editions(s,'星桥')['status'],'pending')
            with s.db() as c:
                self.assertEqual(c.execute("SELECT status FROM jobs WHERE p='远山'").fetchone()[0], 'failed')
            current = self.publish()
            self.assertNotIn('林工', str(current['items']))
            self.assertNotEqual(current['id'],first['id'])
            self.assertEqual(ai.editions(s,'星桥')['pages'][1]['items'],first['items'])
            self.assertTrue(s.dispatch('/retry-wiki',request)['ok'])
            self.assertFalse(ai.wiki_once(s))
            self.config['AUTO_WIKI'] = 'false'
            self.assertEqual(ai.editions(s,'星桥')['status'],'off')

    def test_future_notes_wait_for_the_project_day(self):
        future = dict(id='later', p='星桥', day='2026-04-11', title='未到期', body='晚一天。', closed=[])
        self.save(self.state()['rows'] + [future, dict(future,id='only',p='远山')])
        self.publish()
        self.assertNotIn('晚一天', str((self.inputs,self.reviews)))
        request = dict(project='远山',rev=self.state()['rev'])
        with self.assertRaises(ValueError):
            s.dispatch('/retry-wiki',request)
        with patch.object(facts,'project_day',return_value='2026-04-11'):
            for project in ('星桥','远山'):
                self.assertEqual(ai.editions(s,project)['status'],'stale')
            self.assertFalse(ai.wiki_once(s))
            self.assertTrue(s.dispatch('/retry-wiki',request)['ok'])
            self.assertTrue(ai.wiki_once(s))
            self.assertIn('晚一天',str(self.inputs[-1]))
            self.assertFalse(ai.wiki_once(s))

    def test_disabling_drafts_suspends_pending_work_and_discards_inflight_output(self):
        self.config['AUTO_WIKI']='false'
        with patch.object(s,'WIKI') as wake:
            s.dispatch('/retry-wiki',dict(project='星桥',rev=self.state()['rev']))
            wake.set.assert_not_called()
        self.assertFalse(ai.wiki_once(s))
        self.assertFalse(self.inputs)
        self.config['AUTO_WIKI']='true'

        def disable_after_read(*args):
            self.config['AUTO_WIKI']='false'
            return self.read_inputs(*args)

        with patch.object(runtime_agent,'run_hermes',side_effect=disable_after_read):
            self.assertTrue(ai.wiki_once(s))
            self.assertFalse(ai.wiki_once(s))
        self.assertTrue(self.inputs)
        self.assertFalse(self.reviews)
        self.assertFalse(ai.editions(s,'星桥')['pages'])
        self.config['AUTO_WIKI']='true'

        def disable_after_review(*args):
            self.config['AUTO_WIKI']='false'
            return self.review_inputs(*args)

        with patch.object(s,'chat',side_effect=disable_after_review):
            self.assertTrue(ai.wiki_once(s))
            self.assertFalse(ai.wiki_once(s))
        self.assertTrue(self.reviews)
        with s.db() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM fragments').fetchone()[0],0)
        self.assertFalse(ai.editions(s,'星桥')['pages'])
        self.config['AUTO_WIKI']='true'
        self.publish()

    def test_future(self):
        self.check_hidden_owner(valid_from='2026-04-11')

    def test_expiry_is_exclusive(self):
        self.check_hidden_owner(valid_to='2026-04-10')

    def test_withdrawal_before_first_publication(self):
        owner, _ = self.accept(self.owner, self.phase)
        self.clock.return_value = stamp(9)
        self.accept(dict(retract=owner['id'], reason='登记有误'))
        self.assertNotIn('林工', str(self.publish()['items']))
        self.check_inputs()

    def test_withdrawal_keeps_independent_text_cached(self):
        owner, phase = self.accept(self.owner, self.phase)
        first = self.publish()
        self.check_inputs()
        self.assertEqual({x['factId'] for x in first['items'] if 'factId' in x}, {owner['id'], phase['id']})
        self.manual('n')
        self.check_inputs(owner=True, phase=True)
        self.clock.return_value = stamp(9)
        self.accept(dict(retract=owner['id'], reason='交接信息待核实'))
        current = self.publish()
        self.assertFalse(self.inputs or self.reviews)
        self.assertEqual(current['items'], [x for x in first['items'] if x.get('factId') != owner['id']])
        self.manual('n')
        self.check_inputs(phase=True)

    def test_project_day_applies_to_prerequisites_too(self):
        """At project midnight, neither an expired owner nor its dependent decision survives."""
        self.save(self.state()['rows'] + [dict(id='next', p='星桥', day='2026-04-08',
                                               title='交接', body='星桥改由许工负责。', closed=[])])
        owner, _ = self.accept(dict(self.owner, valid_to='2026-04-10'), self.phase)
        self.clock.return_value = stamp(9)
        self.accept(dict(self.owner, predicate='decision', object='许工', quote='星桥改由许工负责',
                         valid_from='2026-04-08', supportGroups=[[owner['id']]]), key='next')
        with patch.object(work_memory, 'date', wraps=date) as host:
            host.today.return_value = date(2026, 4, 9)
            with patch.object(facts, 'project_day', return_value='2026-04-09'):
                self.manual('n', 'next')
                self.assertIn('许工', str(self.inputs))
                self.check_inputs(owner=True, phase=True)
            self.manual('n', 'next')
        self.assertNotIn('许工', str(self.inputs))
        self.check_inputs(phase=True)

    def test_digest_uses_visible_sources(self):
        self.config['AUTO_DIGEST'] = 'true'
        self.accept(dict(self.owner, valid_from=None), self.phase)
        with patch('datetime.date', wraps=date) as host:
            host.today.return_value = date(2026, 4, 10)
            ai.run_digest(s)
            self.check_inputs(phase=True)
            ai.run_digest(s)
            self.assertFalse(self.inputs or self.reviews)
        report, = ai.saved_reports(s, {})['reports']
        self.assertTrue(report['current'])
        self.assertEqual(report['items'][0]['text'], self.visible)

    def test_digest_expiry_without_a_save(self):
        self.config['AUTO_DIGEST'] = 'true'
        self.accept(dict(self.owner, valid_to='2026-04-10'), self.phase)
        rev = self.state()['rev']
        with patch('datetime.date', wraps=date) as host, patch.object(facts, 'project_day') as project:
            project.return_value = '2026-04-09'
            with patch.object(self, 'visible', '林工'):
                for day in (9, 10):
                    host.today.return_value = date(2026, 4, day)
                    ai.run_digest(s)
            self.inputs.clear()
            self.reviews.clear()
            with patch.object(ai.mem, 'verified_state', wraps=ai.mem.verified_state) as read, \
                    patch.object(facts, 'current_pool', wraps=facts.current_pool) as project_rows:
                reports = s.dispatch('/reports', {})['reports']
                self.assertEqual([r['kind'] for r in reports], ['review', 'proactive'])
                self.assertTrue(all(r['current'] and r['items'][0]['text'] == '林工' for r in reports))
                read.assert_called_once()
                project_rows.assert_called_once()
            project.return_value = '2026-04-10'
            self.assertFalse(any(r['current'] for r in s.dispatch('/reports', {})['reports']))
            ai.run_digest(s)
            self.check_inputs(phase=True)
            ai.run_digest(s)
            self.assertFalse(self.inputs or self.reviews)
            current, previous = s.dispatch('/reports', {})['reports']
            self.assertTrue(current['current'])
            self.assertNotIn('林工', str(current))
            self.assertFalse(previous['current'])
            self.assertEqual(self.state()['rev'], rev)

    def test_digest_stops_if_visibility_changes_during_generation(self):
        self.config['AUTO_DIGEST'] = 'true'
        self.accept(dict(self.owner, valid_to='2026-04-10'))
        with patch('datetime.date', wraps=date) as host, patch.object(facts, 'project_day') as project:
            host.today.return_value = date(2026, 4, 10)
            project.return_value = '2026-04-09'
            def change_day(*args):
                result = self.read_inputs(*args)
                project.return_value = '2026-04-10'
                return result
            with patch.object(runtime_agent, 'run_hermes', side_effect=change_day):
                ai.run_digest(s)
            self.check_inputs(owner=True, phase=True)
            self.assertEqual(s.dispatch('/reports', {})['reports'], [])
            ai.run_digest(s)
            self.check_inputs(phase=True)
            self.assertTrue(s.dispatch('/reports', {})['reports'][0]['current'])

    def test_digest_legacy_and_out_of_project_day(self):
        self.config['AUTO_DIGEST'] = 'true'
        self.save(self.state()['rows'] + [dict(id='future', p='星桥', day='2026-04-10',
                                               title='明日资料', body='未到项目日期', closed=[])])
        legacy = dict(review=ai.mem.digest(ai.REVIEW), items=[dict(text='legacy')])
        with s.db() as c:
            c.execute('INSERT INTO digests VALUES(?,?,?,?)',
                      ('2026-04-10', 'review', self.state()['rev'], ai.mem.wire(legacy)))
        with patch('datetime.date', wraps=date) as host, patch.object(facts, 'project_day') as project:
            host.today.return_value = date(2026, 4, 10)
            project.return_value = '2026-04-09'
            self.assertFalse(s.dispatch('/reports', {})['reports'][0]['current'])
            ai.run_digest(s)
            self.assertTrue(self.inputs)
            self.assertNotIn('未到项目日期', str((self.inputs, self.reviews)))
            self.assertTrue(s.dispatch('/reports', {})['reports'][0]['current'])
            project.return_value = '2026-04-10'
            self.assertFalse(s.dispatch('/reports', {})['reports'][0]['current'])

    def test_digest_commit_rechecks_context_and_preserves_another_winner(self):
        self.config['AUTO_DIGEST'] = 'true'
        def result(text):
            return dict(items=[dict(text=text, refs=[dict(id='n', quote=self.visible)])])

        def save_during_generation(*args):
            self.save([dict(self.state()['rows'][0], title='修订后')])
            return result('superseded')

        def finish_other_run(*args):
            with patch.object(ai, 'summarize', return_value=result('winner')):
                ai.run_digest(s)
            return result('late')

        with patch('datetime.date', wraps=date) as host:
            host.today.return_value = date(2026, 4, 10)
            with patch.object(ai, 'summarize', side_effect=save_during_generation):
                ai.run_digest(s)
            self.assertEqual(s.dispatch('/reports', {})['reports'], [])
            with patch.object(ai, 'summarize', return_value=result('unverified')), \
                    patch.object(facts, 'project_day', side_effect=['2026-04-10', ValueError('clock')]):
                with self.assertRaisesRegex(ValueError, 'clock'):
                    ai.run_digest(s)
            self.assertEqual(s.dispatch('/reports', {})['reports'], [])
            with patch.object(ai, 'summarize', side_effect=finish_other_run):
                ai.run_digest(s)
            page, = s.dispatch('/reports', {})['reports']
            self.assertTrue(page['current'])
            self.assertNotIn('_inputs', page)
            self.assertEqual(page['items'][0]['text'], 'winner')

    def test_digest_rejects_altered_output_and_rechecks_cached_fragments(self):
        self.config['AUTO_DIGEST'] = 'true'
        with patch('datetime.date', wraps=date) as host:
            host.today.return_value = date(2026, 4, 10)
            ai.run_digest(s)
            original, = s.dispatch('/reports', {})['reports']
            for table in ('digests', 'fragments'):
                for field in ('text', 'quote'):
                    with self.subTest(table=table, field=field), s.db() as c:
                        payload = json.loads(c.execute('SELECT payload FROM ' + table).fetchone()[0])
                        item = payload['items'][0]
                        if field == 'text':
                            item['text'] = '改写后的结论'
                        else:
                            # This is a real but different quote, never reviewed for this claim.
                            item['refs'][0]['quote'] = self.phase['quote']
                        c.execute('UPDATE ' + table + ' SET payload=?', (ai.mem.wire(payload),))
                        if table == 'fragments':
                            c.execute('DELETE FROM digests')
                    if table == 'digests':
                        self.assertFalse(s.dispatch('/reports', {})['reports'][0]['current'])
                    before = len(self.reviews)
                    ai.run_digest(s)
                    self.assertEqual(s.dispatch('/reports', {})['reports'], [original])
                    self.assertEqual(len(self.reviews), before + int(table == 'fragments'))
            with s.db() as c:
                c.execute("UPDATE digests SET payload='{'")
                c.execute("UPDATE fragments SET payload='null'")
            self.assertEqual(s.dispatch('/reports', {})['reports'], [])
            ai.run_digest(s)
            self.assertEqual(s.dispatch('/reports', {})['reports'], [original])

    def test_digest_cannot_commit_an_invisible_reference(self):
        self.config['AUTO_DIGEST'] = 'true'
        self.accept(dict(self.owner, valid_from=None))
        with patch('datetime.date', wraps=date) as host:
            host.today.return_value = date(2026, 4, 10)
            for key, quote in [('n', '林工'), ('other', self.visible), ('n', '[excluded]')]:
                item = dict(text=self.visible, refs=[dict(id=key, quote=quote)])
                with patch.object(ai, 'summarize', return_value=dict(items=[item])):
                    ai.run_digest(s)
                self.assertEqual(s.dispatch('/reports', {})['reports'], [])

    def test_links_reject_hidden_clips_before_model(self):
        self.save(self.state()['rows'] + [dict(id='other', p='远山', day='2026-04-08',
                                               title='进度', body='工装已到货。', closed=[])])
        self.accept(dict(self.owner, valid_from='2026-04-11'))
        first = dict(id='n', p='星桥', kind='insight', version=1, quote=self.visible)
        second = dict(id='other', p='远山', kind='insight', version=1, quote='工装已到货')
        rev = self.state()['rev']
        with patch.object(s, 'chat', return_value='{"pairs":[[0,1]]}') as chat:
            for hidden in ('林工', self.owner['quote'], '[excluded]'):
                with self.assertRaises(ValueError):
                    ai.link_suggestions(s, dict(rev=rev, clips=[dict(first, quote=hidden), second]))
            chat.assert_not_called()
            result = ai.link_suggestions(s, dict(rev=rev, clips=[first, second]))
            self.assertEqual(result['pairs'], [(0, 1)])
            chat.assert_called_once()
            clips = json.loads(chat.call_args.args[1])
            self.assertEqual([c['quote'] for c in clips], [self.visible, second['quote']])
            self.assertNotIn('林工', str(clips))

    def test_revision_rejects_withdrawn_evidence_before_model(self):
        self.save(self.state()['rows'] + [dict(id='doc', p='星桥', day='2026-04-08', wiki=True,
                                               title='简报', body='等待夹具', closed=[])])
        owner, = self.accept(self.owner)
        self.clock.return_value = stamp(9)
        self.accept(dict(retract=owner['id'], reason='纠错'))
        request = dict(rev=self.state()['rev'], doc='doc', paragraph='等待夹具')
        clip = dict(id='n', version=1, quote=self.visible)
        for hidden in ('林工', self.owner['quote'], '[excluded]'):
            with self.assertRaises(ValueError):
                ai.wiki_revision(s, dict(request, clips=[dict(clip, quote=hidden)]))
        self.assertFalse(self.inputs or self.reviews)
        result = ai.wiki_revision(s, dict(request, clips=[clip]))
        self.assertEqual(result['proposal'], dict(text=self.visible, refs=[clip]))
        self.check_inputs()

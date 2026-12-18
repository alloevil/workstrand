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

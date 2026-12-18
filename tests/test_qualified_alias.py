"""Project-specific alias leads must preserve the rest of the question and their source."""
from unittest import TestCase
from unittest.mock import patch

import server
from backend import intelligence, memory_engine as mem, tools, work_memory
from tests import test_refactor as fixtures
from tests.test_core import note, stamp


def row(key, text, project='星桥', **fields):
    return dict(note(key, project), body=text, **fields)


class QualifiedAlias(TestCase):
    setUp, state, save = fixtures.Refactor.setUp, fixtures.Refactor.state, fixtures.Refactor.save
    accept = fixtures.Refactor.accept

    def register(self, key='def', subject='雾松仪', alias='QX9', project='星桥', **dates):
        change = dict(subject=subject, predicate='alias', object=alias,
                      quote=subject + '简称 ' + alias + '。', valid_from='2026-04-08')
        change.update(dates)
        fact, = server.dispatch('/facts', dict(id=key, project=project, rev=self.state()['rev'],
                                              confirm=True, changes=[change]))['changes']
        self.assertEqual(fact['status'], 'Confirmed')
        return dict(note=key, version=fact['evidence']['version'], fact=fact['id'])

    def prepare(self, *extra, body='雾松仪校准。', **dates):
        self.save([row('def', '雾松仪简称 QX9。'), row('hit', body, parent='parent'),
                   row('parent', '现场会议延期。'), row('name', '雾松仪运输。'),
                   row('action', '校准。'), row('half', 'QX9 交接。'), *extra])
        return self.register(**dates)

    def reader(self, project='星桥', **bounds):
        scope = work_memory.Scope.parse(dict(project=project, **bounds))
        return tools.Reader(work_memory.EvidenceSession(server, scope, self.state()['rev']))

    def search(self, query='QX9 calibration', **bounds):
        packet = self.reader(**bounds).respond('look_up', dict(query=query))
        self.assertIn(packet['status'], ('ok', 'empty'))
        return packet['records']

    def check_lead(self, record, basis, rank=1):
        self.assertEqual(record['ranks'], {'aliasLead': rank})
        self.assertEqual(record['aliasBasis'], basis)

    def test_protected_translations_do_not_consume_the_qualified_limit(self):
        keys = ['z' + str(i) for i in range(7)]
        basis = self.prepare(*(row(k, 'QX9 校准。初检。') for k in keys))
        with server.db() as db:
            fts = mem.has_fts(db)
        for bounds in ({}, dict(validOn='2026-04-08', knownAt=stamp(8))):
            for indexed in ({False, True} if fts and not bounds else {False}):
                for count in (5, 6, 7):
                    reader = self.reader(ids=['def', 'hit', *keys[:count]], **bounds)
                    s = reader.session
                    with patch.object(mem, 'has_fts', return_value=indexed):
                        prior = s.lookup('初检', limit=8)
                    self.assertEqual(len(prior), count)
                    for limit in (1, 6, 8):
                        with self.subTest(bounds=bounds, indexed=indexed, count=count, limit=limit):
                            hits, methods = s.search('QX9 calibration', False, limit)
                            self.assertEqual(methods, [work_memory.QUALIFIED])
                            self.assertEqual([r['id'] for r in hits], ['hit'])
                            self.check_lead(hits[0], basis)
                    with self.subTest(bounds=bounds, indexed=indexed, count=count):
                        packet = reader.respond('look_up', dict(query='QX9 calibration'))
                        self.assertEqual([r['id'] for r in packet['records']], ['hit'])
                        self.assertEqual(s.audit[-1]['sources'], ['hit'])
                        self.assertNotIn('contextRecords', packet)
                        self.assertTrue(all(s.used[r['id']] == r for r in prior))

    def test_qualified_filter_preserves_other_channels_and_repeated_weak_hits(self):
        self.save([row('def', '雾松仪简称 QX9。'), row('direct', 'QX9 calibration。初检。'),
                   row('z', 'QX9 校准。初检。'), row('y', 'QX9 校准。'), row('x', '雾松仪校准。'),
                   row('w', 'QX9 校准。初检。'), row('v', 'QX9 校准。')])
        basis = self.register()
        query = 'QX9 calibration'
        for bounds in ({}, dict(knownAt=stamp(8))):
            s = self.reader(**bounds).session
            s.lookup('初检')
            expected = [('direct', {'lexical': 1}), ('y', {'glossary': 1}),
                        ('x', {'aliasLead': 1}), ('v', {'glossary': 2})]
            for limit in (1, 3, 6, 8):
                with self.subTest(bounds=bounds, limit=limit):
                    hits = s.lookup(query, limit=limit)
                    self.assertEqual([(r['id'], r['ranks']) for r in hits], expected[:limit])
                    if len(hits) >= 3:
                        self.check_lead(hits[2], basis)
            with patch.dict(self.config, LOCAL_TERMS=False):
                self.assertEqual([r['id'] for r in s.lookup(query)], ['direct'])

    def test_all_qualified_translations_filtered_still_suppresses_fallback(self):
        self.prepare(row('z', 'QX9 校准。初检。'))
        reader = self.reader(ids=['def', 'z', 'parent'])
        s = reader.session
        prior, = s.lookup('初检')
        query = 'QX9 calibration'
        self.assertEqual(s.search(query, False, 6), ([], [work_memory.QUALIFIED]))
        packet = reader.respond('look_up', dict(query=query))
        self.assertEqual(packet['records'], [])
        self.assertNotIn('contextRecords', packet)
        s.seed(query, 'decision', False)
        self.assertEqual(s.used, {'z': prior})
        self.assertEqual([step['tool'] for step in s.steps[1:]], [work_memory.QUALIFIED] * 2)

    def test_qualified_capacity_obeys_project_and_snapshot(self):
        self.save([row('def', '雾松仪简称 QX9。'), row('a', '雾松仪校准。'), row('z', 'QX9 校准。初检。'),
                   row('other', '云岭仪简称 QX9。', '海桥'), row('b', '云岭仪校准。', '海桥')])
        self.clock.return_value = stamp(9)
        a = self.register(valid_from='2026-04-09')
        b = self.register('other', '云岭仪', project='海桥', valid_from='2026-04-09')
        for bounds, key, basis in [({}, 'a', a), (dict(project=None), 'b', b),
                                   (dict(project=None, ids=['z', 'def', 'a']), 'a', a)]:
            s = self.reader(validOn='2026-04-09', knownAt=stamp(9), **bounds).session
            s.lookup('初检')
            hits = s.lookup('QX9 calibration', limit=1)
            self.assertEqual([r['id'] for r in hits], [key])
            self.check_lead(hits[0], basis)
        for valid, known in [(8, 9), (9, 8)]:
            s = self.reader(None, validOn=stamp(valid)[:10], knownAt=stamp(known)).session
            s.lookup('初检')
            self.assertFalse({'a', 'b'} & {r['id'] for r in s.lookup('QX9 calibration')})

    def test_qualified_pending_batch_cannot_displace_a_new_lexical_hit(self):
        basis = self.prepare(row('z', 'QX9 校准。初检。'), row('y', 'QX9 校准。'))
        s = self.reader().session
        query = 'QX9 calibration'
        pending, methods = s.search(query, False, 2)
        self.assertEqual([r['id'] for r in pending], ['z', 'y'])
        prior, = s.lookup('初检')
        kept, = s.offer(pending, methods[0])
        self.assertEqual((kept['id'], kept['ranks']), ('y', {'glossary': 1}))
        self.assertEqual(s.used['z'], prior)
        fresh = s.lookup(query, limit=2)
        self.assertEqual([r['id'] for r in fresh], ['y', 'hit'])
        self.check_lead(fresh[1], basis)

    def test_complete_query_and_original_evidence(self):
        basis = self.prepare(row('title', '校准', title='雾松仪'), row('split', '雾松仪。校准。'),
                             row('wiki', '雾松仪校准。', wiki=True),
                             row('out', '雾松仪校准。', '海桥'))
        for bounds in ({}, dict(project=None), dict(validOn='2026-04-08'), dict(knownAt=stamp(8))):
            for query in ('QX9 calibration', 'QX9 校准'):
                with self.subTest(query=query, bounds=bounds):
                    packet = self.reader(**bounds).respond('look_up', dict(query=query))
                    self.assertEqual([r['id'] for r in packet['records']], ['hit'])
                    result, = packet['records']
                    self.check_lead(result, basis)
                    self.assertTrue(packet.get('caution'))
                    self.assertEqual(result['body'], '雾松仪校准。')
                    self.assertEqual(result['citation'], dict(id='hit', line=1))

    def test_bare_alias_and_precise_literal(self):
        self.prepare(row('literal', 'QX9 校准'))
        bare = {r['id']: r for r in self.search('QX9')}
        self.assertIn('alias', bare['hit']['ranks'])
        self.assertIn('alias', bare['name']['ranks'])
        self.assertNotIn('aliasLead', bare['hit']['ranks'])
        records = self.search('QX9 校准')
        self.assertEqual(records[0]['id'], 'literal')
        self.assertNotIn('aliasLead', records[0]['ranks'])
        self.assertNotIn('aliasBasis', records[0])
        self.assertFalse({r['id'] for r in records} - {'literal', 'hit'})

    def test_ambiguous_alias_keeps_only_an_exact_qualified_phrase(self):
        self.prepare(row('second', '云岭仪简称 QX9。'), row('other', '云岭仪校准。'),
                     row('literal', 'QX9 校准'))
        self.register('second', '云岭仪')
        for bounds in ({}, dict(project=None), dict(validOn='2026-04-08')):
            with self.subTest(bounds=bounds):
                rows = self.search('QX9 校准', **bounds)
                self.assertEqual([r['id'] for r in rows], ['literal'])
                self.assertNotIn('aliasBasis', rows[0])
                self.assertNotIn('aliasLead', rows[0]['ranks'])

    def test_same_alias_in_separate_projects(self):
        first = self.prepare(row('otherDef', '云岭仪简称 QX9。', '海桥'),
                             row('otherHit', '云岭仪校准。', '海桥'),
                             row('wrongA', '云岭仪校准。'), row('wrongB', '雾松仪校准。', '海桥'))
        second = self.register('otherDef', '云岭仪', project='海桥')
        expected = {'hit': first, 'otherHit': second}
        rows = self.search(project=None)
        self.assertCountEqual([r['id'] for r in rows], expected)
        for rank, result in enumerate(rows, 1):
            self.check_lead(result, expected[result['id']], rank)
        hit, = self.search(project='海桥')
        self.assertEqual(hit['id'], 'otherHit')
        self.check_lead(hit, second)

    def test_no_transitive_alias_or_authority_expansion(self):
        basis = self.prepare(row('second', '雪岭仪简称 雾松仪。'), row('distant', '雪岭仪校准。'))
        self.register('second', '雪岭仪', '雾松仪')
        self.assertFalse(self.search())
        self.assertFalse(self.search('雾松仪 calibration'))
        self.assertFalse(self.search(ids=['hit', 'distant']))
        packet = self.reader(ids=['def', 'hit']).respond('look_up', dict(query='QX9 calibration'))
        result, = packet['records']
        self.check_lead(result, basis)
        self.assertNotIn('雪岭仪', str(packet))

    def test_hidden_target_or_late_record_cannot_supply_a_lead(self):
        self.prepare(row('late', '雾松仪校准。', day='2099-01-01'))
        self.accept(dict(self.phase, object='雾松仪', quote='雾松仪校准', valid_from=None), key='hit')
        for bounds in ({}, dict(knownAt=stamp(8)), dict(validOn='2026-04-08')):
            with self.subTest(bounds=bounds):
                rows = self.search(**bounds)
                self.assertFalse(any('aliasLead' in r['ranks'] or 'aliasBasis' in r for r in rows))
                self.assertNotIn('hit', [r['id'] for r in rows])

    def test_effective_interval_and_transaction_clock(self):
        self.clock.return_value = stamp(9)
        basis = self.prepare(valid_from='2026-04-09', valid_to='2026-04-11')
        self.clock.return_value = stamp(10)
        self.accept(dict(retract=basis['fact'], reason='缩写误录'), key='def')
        self.assertNotIn('hit', [r['id'] for r in self.search()])
        with patch.object(mem, 'search', side_effect=AssertionError('live index')), \
                patch.object(mem, 'embed', side_effect=AssertionError('live vector')):
            for day, known, allowed in [(8, 9, False), (9, 8, False), (9, 9, True),
                                        (10, 9, True), (11, 9, False), (9, 10, False)]:
                with self.subTest(day=day, known=known):
                    rows = self.search(validOn=stamp(day)[:10], knownAt=stamp(known))
                    if allowed:
                        self.assertEqual([r['id'] for r in rows], ['hit'])
                        self.check_lead(rows[0], basis)
                    else:
                        self.assertNotIn('hit', [r['id'] for r in rows])
                        self.assertNotIn('aliasBasis', str(rows))

    def test_open_does_not_turn_a_lead_into_proof(self):
        basis = self.prepare(body='尚未执行雾松仪校准。')
        self.check_counterevidence('尚未执行雾松仪校准。', basis)
        self.clock.return_value = stamp(9)
        rows = self.state()['rows']
        next(r for r in rows if r['id'] == 'hit')['body'] = '雾松仪校准尚未执行。'
        self.save(rows)
        self.check_counterevidence('雾松仪校准尚未执行。', basis)

    def check_counterevidence(self, body, basis):
        reader = self.reader()
        lead = reader.respond('look_up', dict(query='QX9 calibration'))
        expanded = reader.respond('open_record', dict(id='hit'))
        for packet in (lead, expanded):
            self.assertTrue(packet.get('caution'))
            hit, = packet['records']
            self.check_lead(hit, basis)
        with patch.object(server, 'chat', return_value='{"verdicts":[{"index":0,"verdict":"supported"}]}'):
            for text, quote, keep in [(body, body, True), ('已完成校准', body, False),
                                      ('雾松仪校准', '雾松仪校准', False), (body, '雾松仪校准', False)]:
                with self.subTest(text=text, quote=quote):
                    item = dict(text=text, refs=[dict(id='hit', quote=quote)])
                    result = intelligence.review(server, mem.wire(dict(items=[item])), reader.session.sources,
                                                 originals=reader.session.allowed)
                    self.assertEqual(result['items'], [item] if keep else [])

    def test_no_match_never_relaxes_a_known_qualified_query(self):
        self.save([row('def', '雾松仪简称 QX9。'), row('name', '雾松仪入库。'),
                   row('decision', '暂缓采购', decisions=[dict(version=1, state='confirmed', quote='暂缓采购')])])
        self.register()
        query = 'QX9 calibration'
        for bounds in ({}, dict(knownAt=stamp(8)), dict(validOn='2026-04-08')):
            with self.subTest(bounds=bounds):
                reader = self.reader(**bounds)
                empty = reader.respond('look_up', dict(query=query))
                self.assertEqual(empty['status'], 'empty')
                self.assertEqual(empty['records'], [])
                self.assertFalse(empty.get('contextRecords'))
                self.assertFalse(reader.session.sources)
                for role in ('research', 'decision'):
                    session = self.reader(**bounds).session
                    session.seed(query, role, False)
                    self.assertEqual(session.records, [])
                    self.assertNotIn('recent', str(session.steps))
        # Other questions still receive useful project context.
        regular = self.reader().respond('look_up', dict(query='入库'))
        self.assertTrue(regular.get('contextRecords'))

    def test_local_terms_off_requires_literal_qualifier_not_a_bare_alias(self):
        basis = self.prepare()
        self.config['LOCAL_TERMS'] = False
        for bounds in ({}, dict(validOn='2026-04-08')):
            with self.subTest(bounds=bounds):
                self.assertFalse(self.search('QX9 calibration', **bounds))
                hit, = self.search('QX9 校准', **bounds)
                self.assertEqual(hit['id'], 'hit')
                self.check_lead(hit, basis)

    def test_one_result_does_not_authorize_other_project_context(self):
        self.save([row('def', '雾松仪简称 QX9。'), row('hit', '雾松仪校准。'),
                   row('parent', '会议纪要'), row('other', '雾松仪润滑。')])
        basis = self.register()
        reader = self.reader()
        packet = reader.respond('look_up', dict(query='QX9 calibration'))
        self.assertFalse(packet.get('contextRecords'))
        self.assertEqual([r['id'] for r in reader.session.sources], ['hit'])
        self.check_lead(packet['records'][0], basis)

    def test_visibility_before_confirmation_and_after_source_edit(self):
        definition = row('def', '雾松仪简称 QX9。')
        self.save([definition, row('hit', '雾松仪校准。')])
        self.clock.return_value = stamp(9)
        basis = self.register()
        self.assertNotIn('hit', [r['id'] for r in self.search(knownAt=stamp(8))])
        self.clock.return_value = stamp(10)
        rows = self.state()['rows']
        original = next(r for r in rows if r['id'] == 'def')
        original.update(versions=[definition], body='档案。\n' + definition['body'])
        self.save(rows)
        current = self.search()
        previous = self.search(knownAt=stamp(9))
        self.assertEqual([r['id'] for r in current], ['hit'])
        self.assertEqual([r['id'] for r in previous], ['hit'])
        self.check_lead(current[0], dict(basis, version=2))
        self.check_lead(previous[0], basis)
        self.clock.return_value = stamp(11)
        original.update(body='原缩写登记已作废。')
        self.save(rows)
        self.assertFalse(self.search())

    def check_masked_basis(self, **bounds):
        opened, = self.reader(**bounds).respond('open_record', dict(id='a'))['records']
        self.assertEqual(opened['body'], '[excluded]')
        for tool, args in [('look_up', dict(query='A1 calibration')), ('look_up', dict(query='A1')),
                           ('timeline_query', {}), ('entity_resolve', dict(query='A1'))]:
            with self.subTest(bounds=bounds, tool=tool, args=args):
                packet = self.reader(**bounds).respond(tool, args)
                self.assertEqual(packet['status'], 'empty')
                self.assertFalse(packet['records'])
                self.assertFalse(packet.get('items'))
                self.assertNotIn('A1', str(packet))

    def test_alias_overlap_with_expired_longer_quote(self):
        quote = '恒温箱别名 A1'
        body = quote + '；负责人小王'
        self.save([row('a', body), row('r', '恒温箱校准')])
        self.accept(dict(subject='恒温箱', predicate='alias', object='A1', valid_from='2026-04-08',
                         quote=quote),
                    dict(subject='星桥', predicate='owner', object='小王', quote=body,
                         valid_from='2026-04-08', valid_to='2026-04-09'), key='a')
        self.check_masked_basis(validOn='2026-04-09')
        self.check_masked_basis()
        past = self.reader(validOn='2026-04-08').respond('timeline_query', {})
        self.assertEqual({r['predicate'] for r in past['items']}, {'alias', 'owner'})

    def test_compare_does_not_expose_a_masked_replacement(self):
        old, new = '旧温箱别名 A1', '恒温箱别名 A1'
        day = '2026-04-01'
        self.save([
            row('p', old, day=day, decisions=[dict(quote=old, version=1, state='withdrawn', replacedBy='a')]),
            row('a', new, day=day, replaces=dict(id='p', quote=old),
                decisions=[dict(quote=new, version=1, state='confirmed')]),
            row('r', '恒温箱校准未完成。', day=day)])
        alias, = self.accept(dict(subject='恒温箱', predicate='alias', object='A1',
                                  quote=new, valid_from=day), key='a')
        for ids in (['a', 'r'], ['p', 'a', 'r']):
            with self.subTest(ids=ids):
                reader = self.reader(ids=ids, validOn='2026-04-05', knownAt=stamp(8))
                visible = 'p' in ids
                self.assertEqual(reader.session.visible['a']['body'], new if visible else '[excluded]')
                timeline = reader.respond('timeline_query', {})
                self.assertEqual([f['id'] for f in timeline['items']], [alias['id']] if visible else [])
                delta = reader.respond('state_compare', dict(day='2026-04-03'))
                self.assertEqual(delta['added'], [])
                self.assertEqual(delta['removed'], [])
                self.assertNotIn('A1', str(delta))

    def test_compare_preserves_expiry_and_snapshot_bounds(self):
        self.clock.return_value = stamp(9)
        basis = self.prepare(valid_to='2026-04-09')
        bounds = dict(start='2026-04-08', end='2026-04-09', validOn='2026-04-09', knownAt=stamp(9))
        earlier = dict(day='2026-04-08')
        reader = self.reader(**bounds)
        delta = reader.run('state.compare', earlier)
        self.assertEqual([f['id'] for f in delta['removed']], [basis['fact']])
        self.assertFalse(delta['added'])
        self.assertFalse(reader.session.sources)
        for scope in (dict(knownAt=stamp(8)), dict(ids=['hit']), dict(project='海桥')):
            with self.subTest(scope=scope):
                restricted = self.reader(**dict(bounds, **scope))
                self.assertEqual(restricted.run('state.compare', earlier), dict(added=[], removed=[]))
        for day in ('2026-04-07', '2026-04-10'):
            with self.subTest(day=day), self.assertRaisesRegex(ValueError, 'Outside effective time'):
                reader.run('state.compare', dict(day=day))
        self.save(self.state()['rows'] + [row('other', '新增记录')])
        with self.assertRaisesRegex(ValueError, 'stale'):
            reader.run('state.compare', earlier)

    def test_alias_inside_decision_requires_visible_support(self):
        quote = '恒温箱别名 A1'
        support = row('support', '核对缩写文件。', day='2026-04-07')
        decision = dict(quote=quote, version=1, state='confirmed', support=dict(support, version=1))
        self.save([row('a', quote, decisions=[decision]), row('r', '恒温箱校准'), support])
        self.accept(dict(subject='恒温箱', predicate='alias', object='A1', quote=quote,
                         valid_from='2026-04-08'), key='a')
        self.check_masked_basis(start='2026-04-08', end='2026-04-09')
        for bounds in ({}, dict(validOn='2026-04-08'), dict(knownAt=stamp(8))):
            self.check_masked_basis(ids=['a', 'r'], **bounds)
            full = self.reader(ids=['a', 'r', 'support'], **bounds).respond('timeline_query', {})
            self.assertEqual([f['evidence']['quote'] for f in full['items']], [quote])

    def test_translation_without_alias_substitution_is_glossary_only(self):
        self.save([row('def', '雾松仪简称 QX9。'), row('hit', 'QX9 校准。'),
                   row('suffix', 'QX90 校准。'), row('prefix', 'XQX9 校准。')])
        self.register()
        records = self.search()
        self.assertEqual([r['id'] for r in records], ['hit'])
        hit, = records
        self.assertEqual(hit['ranks'], {'glossary': 1})
        self.assertNotIn('aliasBasis', hit)

    def test_alias_is_an_identifier_even_when_its_spelling_is_in_the_dictionary(self):
        self.save([row('def', '雾松仪简称 forklift。'), row('hit', '雾松仪校准。'),
                   row('other', '叉车校准。'), row('otherProject', '雾松仪校准。', '海桥')])
        basis = self.register(alias='forklift')
        for bounds in ({}, dict(project=None), dict(validOn='2026-04-08')):
            with self.subTest(bounds=bounds):
                rows = self.search('forklift calibration', **bounds)
                self.assertEqual([r['id'] for r in rows], ['hit'])
                self.check_lead(rows[0], basis)

    def test_reverse_mapping_preserves_model_boundaries_and_unknown_modifiers(self):
        self.save([row('def', '雾松仪简称 QX9。'), row('target', 'QX9 校准。'),
                   row('suffix', 'QX90 校准。'), row('prefix', 'XQX9 校准。')])
        basis = self.register()
        rows = self.search('雾松仪校准')
        self.assertEqual([r['id'] for r in rows], ['target'])
        self.check_lead(rows[0], basis)
        self.assertFalse(self.search('精密雾松仪校准'))

    def test_multiple_names_and_clause_breaks_do_not_compose(self):
        self.prepare(row('second', '云岭仪简称 TP7。'), row('both', '雾松仪 云岭仪校准。'),
                     row('literal', 'QX9 TP7 calibration'))
        self.register('second', '云岭仪', 'TP7')
        rows = self.search('QX9 TP7 calibration')
        self.assertEqual([r['id'] for r in rows], ['literal'])
        self.assertIn('lexical', rows[0]['ranks'])
        for query in ('QX9。校准', 'QX9\n校准', 'QX9[excluded]校准', 'QX9 TP7 校准'):
            with self.subTest(query=query):
                self.assertFalse(self.search(query))

    def test_qualified_alias_requires_both_names_in_one_visible_clause(self):
        text = '雾松仪到货。QX9 待核实。'
        self.save([row('def', text), row('hit', '雾松仪校准。')])
        self.accept(dict(subject='雾松仪', predicate='alias', object='QX9', quote=text,
                         valid_from='2026-04-08'), key='def')
        self.assertFalse(self.search())

    def test_english_substring_does_not_capture_an_unrelated_query(self):
        self.save([row('def', '信息部简称 IT。'), row('audit', 'audit plan'),
                   row('supplier', 'supplier notice')])
        before = self.search('audit supplier')
        self.assertCountEqual([r['id'] for r in before], ['audit', 'supplier'])
        self.register(subject='信息部', alias='IT')
        for bounds in ({}, dict(validOn='2026-04-08')):
            with self.subTest(bounds=bounds):
                rows = self.search('audit supplier', **bounds)
                self.assertCountEqual([r['id'] for r in rows], ['audit', 'supplier'])
                self.assertTrue(all(set(r['ranks']) == {'lexical'} for r in rows))

    def test_qualified_semantic_search_is_offline_and_revision_bound(self):
        basis = self.prepare()
        self.config.update(EMBED_URL='http://mock.invalid', EMBED_NAME='fixture')
        session = self.reader().session
        def vectors(texts, *_args, **_kwargs):
            return [[1.0, 0.0] for _ in texts]
        with patch.object(mem, 'embed', side_effect=vectors) as embed:
            rows, _ = session.search('QX9 calibration', True, 6)
            self.assertEqual([r['id'] for r in rows], ['hit'])
            self.check_lead(rows[0], basis)
            misses, _ = session.search('QX9 replacement', True, 6)
            self.assertFalse(misses)
            embed.assert_not_called()
            self.clock.return_value = stamp(9)
            self.save(self.state()['rows'] + [row('later', '新增日志')])
            with self.assertRaises(ValueError):
                session.search('QX9 calibration', True, 6)
            embed.assert_not_called()

    def test_alias_dependency_outside_requested_dates(self):
        quote = '恒温箱别名 A1'
        support = row('support', '核对缩写文件。', day='2026-04-10')
        decision = dict(quote=quote, version=1, state='confirmed', support=dict(support, version=1))
        self.save([row('a', quote, decisions=[decision]), row('r', '恒温箱校准'), support])
        fact, = self.accept(dict(subject='恒温箱', predicate='alias', object='A1', quote=quote,
                                 valid_from='2026-04-08'), key='a')
        for bounds in (dict(start='2026-04-08', end='2026-04-09'), dict(validOn='2026-04-09'),
                       dict(start='2026-04-08', end='2026-04-09', knownAt=stamp(8))):
            self.check_masked_basis(**bounds)
        for bounds in (dict(start='2026-04-08', end='2026-04-10'), dict(validOn='2026-04-10')):
            with self.subTest(bounds=bounds):
                rows = self.search('A1 calibration', **bounds)
                self.assertEqual([r['id'] for r in rows], ['r'])
                self.check_lead(rows[0], dict(note='a', version=1, fact=fact['id']))

    def test_foreign_alias_cannot_capture_a_local_qualifier(self):
        self.save([row('a', '恒温箱别名 A1'), row('r', '恒温箱校准'),
                   row('b', '校准工序别名 calibration', '海桥')])
        first, = self.accept(dict(subject='恒温箱', predicate='alias', object='A1',
                                  valid_from='2026-04-08', quote='恒温箱别名 A1'), key='a')
        other = dict(subject='校准工序', predicate='alias', object='calibration',
                     valid_from='2026-04-08', quote='校准工序别名 calibration')
        server.dispatch('/facts', dict(id='b', project='海桥', rev=self.state()['rev'],
                                      confirm=True, changes=[other]))
        for project in ('星桥', None):
            for end in ('', '?', '？'):
                with self.subTest(project=project, punctuation=end):
                    rows = self.search('A1 calibration' + end, project=project)
                    self.assertEqual([r['id'] for r in rows], ['r'])
                    self.check_lead(rows[0], dict(note='a', fact=first['id'], version=1))
            for query in ('A1? calibration', 'A1。calibration'):
                with self.subTest(project=project, query=query):
                    self.assertFalse(self.search(query, project=project))

    def test_blocked_owner_also_masks_an_overlapping_alias(self):
        text = '恒温箱别名 A1；负责人小王'
        self.save([row('a', text), row('r', '恒温箱校准'), row('s', '名单已确认')])
        support, = self.accept(dict(subject='星桥', predicate='decision', object='名单已确认',
                                    quote='名单已确认', valid_from='2026-04-08'), key='s')
        self.accept(dict(subject='恒温箱', predicate='alias', object='A1',
                         valid_from='2026-04-08', quote='恒温箱别名 A1'),
                    dict(subject='星桥', predicate='owner', object='小王', quote=text,
                         valid_from='2026-04-08', supportGroups=[[support['id']]]), key='a')
        for bounds in ({}, dict(validOn='2026-04-08')):
            self.check_masked_basis(ids=['a', 'r'], **bounds)
            restored = self.search('A1 calibration', ids=['a', 'r', 's'], **bounds)
            self.assertEqual([r['id'] for r in restored], ['r'])

    def test_range_masking_a_longer_quote_hides_its_embedded_alias(self):
        text = '恒温箱别名 A1；负责人小王'
        self.save([row('a', text, day='2026-04-03'), row('r', '恒温箱校准', day='2026-04-03')])
        self.accept(dict(subject='恒温箱', predicate='alias', object='A1',
                         valid_from='2026-04-02', quote='恒温箱别名 A1'),
                    dict(subject='星桥', predicate='owner', object='小王', quote=text,
                         valid_from='2026-04-01'), key='a')
        self.check_masked_basis(start='2026-04-02', validOn='2026-04-04')
        full = self.search('A1 calibration', start='2026-04-01', validOn='2026-04-04')
        self.assertEqual([r['id'] for r in full], ['r'])

    def test_future_note_cannot_seed_live_alias_but_allows_explicit_backfill(self):
        self.save([row('def', '雾松仪简称 QX9。', day='2099-01-01'), row('hit', '雾松仪校准。')])
        basis = self.register(valid_from='2026-04-08')
        with patch.object(work_memory.facts, 'project_day', return_value='2026-04-08'):
            for query in ('QX9', 'QX9 calibration'):
                with self.subTest(query=query):
                    live = self.search(query)
                    self.assertNotIn('hit', [r['id'] for r in live])
                    self.assertNotIn('aliasBasis', str(live))
            backfill = self.search(validOn='2026-04-08')
            self.assertEqual([r['id'] for r in backfill], ['hit'])
            self.check_lead(backfill[0], basis)

    def test_current_pool_accepts_authorized_plain_decision_support(self):
        quote = '恒温箱别名 A1'
        support = row('support', '核对缩写文件。', day='2026-04-10')
        decision = dict(quote=quote, version=1, state='confirmed', support=dict(support, version=1))
        self.save([row('a', quote, decisions=[decision]), row('r', '恒温箱校准'), support])
        alias, = self.accept(dict(subject='恒温箱', predicate='alias', object='A1', quote=quote,
                                  valid_from='2026-04-08'), key='a')
        rows = self.state()['rows']
        self.assertFalse(next(r for r in rows if r['id'] == 'support').get('factLog'))
        for include, day, visible in [(True, 10, True), (False, 10, False), (True, 9, False)]:
            with self.subTest(include=include, day=day):
                selected = [r for r in rows if include or r['id'] != 'support']
                pool = work_memory.facts.current_pool(selected, server.opt, days={'星桥': stamp(day)[:10]})
                self.assertEqual(pool['a']['body'], quote if visible else '[excluded]')
                self.assertEqual([f['id'] for f in pool['a']['factLog']], [alias['id']] if visible else [])

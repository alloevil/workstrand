"""Synthetic glossary contrasts. No encoder or external vocabulary is required."""
from unittest import TestCase
from unittest.mock import patch

import server
from backend import intelligence, lexicon, memory_engine as mem, terminology, tools, work_memory
from tests import test_refactor as fixtures
from tests.test_core import note, stamp


def sample_lexicon():
    return lexicon.Lexicon({
        'object': [
            ['工单', 'work order', '作业单'],
            ['探头', 'probe', '探针'],
            ['载带', 'carrier tape'],
            ['托盘', 'pallet'],
            ['印章', 'seal'],
            ['封条', 'seal'],
        ],
        'action': [
            ['校准', '校正', 'calibrate', 'calibration'],
            ['撤销', '撤单', 'cancel', 'cancellation'],
            ['清洗', 'wash', 'washing'],
            ['切割', 'cut'],
            ['复制', 'copy'],
        ],
        'attribute': [['精密', 'precision'], ['柔性', 'flexible']],
    })


TERM_SEPARATORS = ('-', '  ', '\t', *'‐‑‒–—−')


class TerminologySeparators(TestCase):
    def test_all_public_multiword_surfaces(self):
        terms = {word: group for word, group in terminology.GROUPS.items()
                 if word.isascii() and ' ' in word}
        self.assertTrue(terms)
        for word, group in terms.items():
            for separator in TERM_SEPARATORS:
                with self.subTest(word=word, separator=separator):
                    surface = word.replace(' ', separator)
                    self.assertEqual(terminology.parse(surface), [group])
                    row = dict(note(), title='', body=surface)
                    channels, _ = terminology.candidates(group[1].split('|')[0], {'n': row})
                    self.assertEqual(channels, {'terminology': ['n']})
        self.assertEqual(terminology.parse('ＲＯＴＡＴＩＯＮ－ＳＰＥＥＤ drift'),
                         terminology.parse('rotation speed drift'))

    def test_registered_phrase_does_not_change_name_matching(self):
        name = 'Delivery Date'
        for separator in TERM_SEPARATORS:
            query = name.replace(' ', separator)
            ordinary = separator.isascii()
            with self.subTest(separator=separator):
                self.assertEqual(terminology.contains(query, name), ordinary)
                self.assertEqual(work_memory._named_anchors(query, {name}), {name} if ordinary else set())

    def test_surface_normalization_preserves_query_boundaries(self):
        for query in ('custom delivery-date', 'delivery-date custom', 'delivery\ndate',
                      'preDelivery-date', 'delivery-dates', 'delivery-date_X', 'delivery/date',
                      ' -\t-- ', 'delivery-date power-loss', 'A-1', 'P0-P1', 'v2.1', 'hydraulic—pump', 'delivery' + ' ' * 69 + 'date'):
            with self.subTest(query=query):
                self.assertEqual(terminology.parse(query), [])
        for barrier in ('_', '/', '.', '+', ':', '\n', '[excluded]', ',', '。'):
            surface = 'delivery' + barrier + 'date'
            with self.subTest(barrier=barrier):
                self.assertEqual(terminology.parse(surface), [])
                self.assertEqual(terminology.candidates('交期', {'n': dict(note(), body=surface)}), ({}, False))
        self.assertFalse(terminology.contains('Alpha—Beta', 'Alpha Beta'))
        self.assertEqual(terminology.parse('delivery' + ' ' * 68 + 'date'),
                         [terminology.GROUPS['delivery date']])


class Composition(TestCase):
    def setUp(self):
        self.lex = sample_lexicon()

    def hits(self, query, *bodies):
        rows = {str(i): dict(note(str(i)), body=body, title='') for i, body in enumerate(bodies)}
        return self.lex.candidates(query, rows)

    def test_complete_composition_in_both_languages(self):
        for query, answer, unrelated in [
            ('探头校准', 'calibrate probe', 'wash probe'),
            ('calibration probe', '校准探针', '清洗探针'),
            ('校正探头', '探针校准', '托盘校准'),
            ('撤销工单', 'work order cancellation', 'order cancellation'),
            ('cancel work order', '作业单撤销', '工单清洗'),
            ('CALIBRATE PROBE', 'probe calibration', 'pallet calibration'),
            ('precision probe', '精密探头', '柔性探头'),
            ('柔性载带', 'flexible carrier tape', 'precision carrier tape'),
        ]:
            with self.subTest(query=query):
                self.assertEqual(self.hits(query, answer, unrelated), ['0'])

    def test_phrase_order_and_connectors(self):
        for query, answer in [
            ('probe', '探针'),
            ('校准探针', 'calibrate probes'),
            ('校准探针', 'probe was calibrated'),
            ('切割载带', 'cutting carrier tapes'),
            ('工单复制', 'copied work orders'),
            ('校准探头', 'calibration of the probe'),
            ('calibrate the probe', '已校准探针'),
            ('probe calibration', '探头已校准'),
            ('工作台探头', '工作台probe'),
            ('precision probe calibration', '校正精密探头'),
            ('Q17 probe', 'Q17探针'),
            ('sterile probe', 'sterile 探头'),
        ]:
            with self.subTest(query=query):
                self.assertEqual(self.hits(query, answer), ['0'])
        self.assertEqual(self.hits('pallet probe', '探头托盘'), [])
        self.assertEqual(self.hits('calibrate probe', '探头和校准', '校准其他探针'), [])

    def test_literal_order_then_translation_then_reordering(self):
        self.assertEqual(self.hits('probe calibration', 'probe calibration', '探头校准', '校正探针'),
                         ['0', '1', '2'])

    def test_keep_a_denial_and_a_whole_statement_without_crossing_scores(self):
        self.assertEqual(self.hits('calibrate probe', '尚未校准探头。', '校准探头？', '已校准探头。', '请勿校准探头',
                                   'calibrate probe.', 'do not calibrate probe'),
                         ['4', '5', '0', '2', '3', '1'])
        self.assertEqual(self.hits('calibrate probe', '已校准探头', '校准探头？', '校准探头', '请勿校准探头'),
                         ['2', '3', '1', '0'])

    def test_mentions_and_titles_cannot_supply_a_complete_body(self):
        mentions = ['校准探头？', '如果获准，校准探头', '不要校准探头', '请勿校准探头', '正在校准探头',
                    '进行校准探头', '再次校准探头', '校准探头。仅为演练。', '校准探头。。', '校准探头[excluded]',
                    '校准探头和托盘', '校准探头' + ' ' * 81, '校准探头\n']
        rows = {str(i): dict(note(str(i)), title='', body=text) for i, text in enumerate(mentions)}
        rows['title'] = dict(note('title'), title='校准探头', body='本项未执行')
        rows['split'] = dict(note('split'), title='校准', body='探头')
        rows['a'] = dict(note('a'), title='校准探头。', body='', day='2026-04-06')
        self.assertEqual(self.lex.candidates('calibrate probe', rows),
                         ['a', *sorted(set(rows) - {'a', 'split'}, reverse=True)])
        self.assertEqual(self.hits('校准探头', 'did not calibrate the probe.', 'do not calibrate the probe',
                                   'calibrated the probe again', 'being calibrated the probe', 'calibrate probe?'),
                         ['0', '4', '3', '2', '1'])
        self.assertEqual(self.hits('正在校准探头', 'calibrated the probe.', 'calibrating the probe now'),
                         ['1', '0'])

    def test_title_matches_once_even_when_body_also_matches(self):
        rows = {'a': dict(note('a'), title='校正探头', body=''),
                'b': dict(note('b'), title='校正探头', body='探针校准')}
        found = self.lex.candidates('calibrate probe', rows)
        self.assertCountEqual(found, ['a', 'b'])
        self.assertEqual(self.lex.candidates('calibrate probe', dict(reversed(list(rows.items())))), found)

    def test_derived_progressives_and_single_concepts_keep_prior_order(self):
        self.assertEqual(self.hits('校准探头', 'calibrated the probe', 'calibrating the probe',
                                   'was calibrating the probe', 'is calibrating the probe',
                                   'has been calibrating the probe', 'calibrate the probe?'),
                         ['0', '5', '4', '3', '2', '1'])
        self.assertEqual(self.hits('calibrating probe', '校准探头。', '校准探头？'), ['1', '0'])
        self.assertEqual(self.hits('calibrate', '校准。', '校准？'), ['1', '0'])
        # An explicitly registered surface ending in -ing remains eligible.
        self.assertEqual(self.hits('清洗探头', 'washing probes', 'wash probe?'), ['0', '1'])
        self.assertEqual(self.hits('复制工单', 'copies work orders', 'copy work order?'), ['0', '1'])

    def test_only_positioned_connectors_and_factual_denials_break_ties(self):
        self.assertEqual(self.hits('探头校准', 'the probe was calibrated', 'is the probe calibrated',
                                   'probe was was calibrated', 'the the probe calibrated', 'probe calibration?'),
                         ['0', '4', '3', '2', '1'])
        self.assertEqual(self.hits('calibrate probe', '已校准了探头', '校准探头的', '了校准探头',
                                   '校准已探头', '已已校准探头', '校准探头？'), ['0', '5', '4', '3', '2', '1'])
        self.assertEqual(self.hits('probe calibration', '探头的校准', '探头校准？'), ['0', '1'])
        self.assertEqual(self.hits('探头校准', 'calibration of the probe', 'probe calibration?'), ['0', '1'])
        self.assertEqual(self.hits('calibrate probe', '校准探头', '仍未校准探头', '请勿校准探头'), ['1', '0', '2'])
        for denial in ("didn't calibrate the probe", 'didn’t calibrate the probe', 'never calibrated the probe'):
            with self.subTest(denial=denial):
                self.assertEqual(self.hits('校准探头', 'calibrated the probe', denial, 'do not calibrate the probe'),
                                 ['1', '0', '2'])

    def test_english_negative_statements_are_stricter_than_counterevidence(self):
        target = tuple(k for k, _ in self.lex._scan('wash probe'))
        for text in ('Did not wash the probe', "Didn't wash the probe", 'Never washed the probe',
                     'Not yet washed the probe'):
            self.assertTrue(self.lex._whole(text, target), text)
        for text in ('Never wash the probe', 'Has not washing probes', 'Had not washing probes',
                     'Not yet washing probes', 'Is not washing probes', 'Did not washing probes',
                     'Did not washed the probe', 'Never washing probes', 'Not yet wash the probe'):
            self.assertFalse(self.lex._whole(text, target), text)
        for prefix in ('Has not', 'Is not', 'Are not', 'Was not'):
            self.assertFalse(self.lex._whole(prefix + ' the probe washed', target[::-1]))
        self.assertEqual(self.hits('清洗探头', 'washed probes', 'never wash probes', 'do not wash probes',
                                   "don't wash probes", 'please do not wash probes'), ['0', '4', '3', '2', '1'])
        self.assertEqual(self.hits('清洗探头', 'never washed probes', 'wash probes?', 'have never washed probes'),
                         ['0', '2', '1'])

    def test_no_splicing_across_boundaries(self):
        rows = ['探头' + boundary + '校准' for boundary in
                ['。', '，', '；', '\n', '\r\n', '\u2028', '\u2029', '[excluded]', '和托盘', '与载带']]
        self.assertEqual(self.hits('probe calibration', *rows), [])
        row = dict(note(), title='探头', body='校准')
        self.assertEqual(self.lex.candidates('probe calibration', {'n': row}), [])
        self.assertEqual(self.hits('probe calibration', '探头', '校准'), [])

    def test_invalid_prepositions_and_unbounded_gaps(self):
        for query in ('of probe', 'probe of', 'calibration of probe of pallet', 'the the the the probe'):
            with self.subTest(query=query):
                self.assertEqual(self.hits(query, '探针', '校准探针', '托盘探针校准'), [])
        self.assertEqual(self.hits('probe calibration', '探头' + '的' * 40 + '校准'), [])

    def test_no_word_fragments(self):
        self.assertEqual(self.hits('校准探头', 'calibrate probelet', 'recalibrate probe',
                                   'calibrate probe2', 'calibrate probe_v2', 'calibrate xprobe'), [])
        self.assertEqual(self.hits('校准探针', 'ＣＡＬＩＢＲＡＴＥ　ＰＲＯＢＥ'), ['0'])

    def test_ambiguous_surface_has_no_translation(self):
        self.assertEqual(self.hits('wash seal', '清洗印章', '清洗封条'), [])
        self.assertEqual(self.hits('清洗印章', 'wash seal', '清洗封条'), [])

    def test_unknown_modifiers_and_ids_are_never_dropped(self):
        for query, candidates in [
            ('sterile probe', ['探头', '精密探头', '清洗探头']),
            ('海蓝探头', ['probe', 'flexible probe']),
            ('Q17 probe', ['探头', 'Q170探头', 'Q18探头', 'XQ17探头']),
            ('精密探头校准', ['calibrate probe', 'wash precision probe', 'calibrate flexible probe']),
            ('probe calibration Q17', ['探头校准', '探针校正 Q71']),
        ]:
            with self.subTest(query=query):
                self.assertEqual(self.hits(query, *candidates), [])

    def test_empty_or_unknown_inputs(self):
        for query in ('', '   ', '---', 'unknown', '[excluded]', 'X' * 9999):
            with self.subTest(query=query):
                self.assertEqual(self.hits(query, '探头校准'), [])
        self.assertEqual(self.hits('probe calibration'), [])


class DoubledConsonants(TestCase):
    def test_same_action_group_controls_spelling(self):
        lex = lexicon.Lexicon({'action': [['occur', 'occurring'], ['refer'], ['referring'],
                                         ['travel', 'traveling', 'travelling'], ['hand over', 'overring'],
                                         ['set', 'setting']],
                               'object': [['prefer', 'preferring']]})
        self.assertEqual(lex.index['occurred'][('occurred',)], {('action', 0)})
        for form in ('occured', 'occuring', 'referred', 'travelled', 'preferred', 'overred', 'setted'):
            self.assertNotIn(form, lex.index)
        self.assertIn('traveled', lex.index)
        # Explicit ownership takes precedence over a corrected guess.
        other = lexicon.Lexicon({'action': [['occur', 'occurring']], 'attribute': [['occurred']]})
        self.assertEqual(other.index['occurred'][('occurred',)], {('attribute', 0)})

    def test_public_spelling_and_supplement_boundaries(self):
        lex = lexicon._primary
        for form in ('submited', 'submiting', 'stired', 'stiring', 'distiled', 'distiling',
                     'reseted', 'reseting', 'resetted', 'cancelled'):
            self.assertNotIn(form, lex.index, form)
        for base, past in [('submit', 'submitted'), ('stir', 'stirred'), ('distil', 'distilled'),
                           ('scan', 'scanned'), ('cancel', 'canceled'), ('reset', 'reset')]:
            self.assertEqual(lex.index[past][(past,)], lex.index[base][(base,)])
        self.assertEqual({form for _, form in lex.corrected}, {('submitted',), ('stirred',)})
        self.assertTrue(lex.explicit.isdisjoint(lex.corrected))
        self.assertFalse(lexicon._pair('submitted report'))
        rows = {'us': dict(note('us'), body='Canceled purchase order.'),
                'uk': dict(note('uk'), body='Cancelled purchase order.')}
        self.assertEqual(lexicon.candidates('撤销采购单', {'uk': rows['uk']}), ['uk'])
        self.assertEqual(lexicon.candidates('撤销采购单', rows), ['us'])

    def test_corrected_action_is_not_the_actor_or_an_identifier_fragment(self):
        for query, hits, misses in [
            ('submit manager', [], ['Manager submitted test report.', 'Manager submitted approval.',
                                    'Manager submitted confidential test report.', 'Manager submitted approved test report.',
                                    'Manager submitted the confidential test report.',
                                    'Manager submitted report.', 'Manager submitted Q42.']),
            ('提交报告', ['Submitted report.', 'Report submitted.', 'Report submitted delayed.'],
             ['Unsubmitted report.', 'Submitted_1 report.', 'Submitted-42 report.', 'Submitted9 report.']),
            ('打印报告', ['Report printed approval.'], []),
        ]:
            with self.subTest(query=query):
                rows = {str(i): dict(note(str(i)), body=t) for i, t in enumerate(hits + misses)}
                self.assertCountEqual(lexicon.candidates(query, rows), [str(i) for i in range(len(hits))])


class AnchoredOverlap(TestCase):
    def test_unique_explicit_bilingual_anchors_only(self):
        native = {'object': [['箱体', 'housing'], ['托盘', 'tray'], ['印章', 'seal'], ['封条', 'seal']]}
        terms = {'equipment': (
            '箱体|housing|enclosure|箱|trays',   # single character and inferred plural conflict
            '箱体|housings|derived',              # inferred anchors cannot authorize a join
            '箱体|容器', 'tray|plate',            # one language
            '箱体|tray|mixed', '印章|seal|stamp', # different owners and ambiguous anchor
            '箱体|housing|case', '托盘|tray|CASE',
            '托盘|tray|托板', '托板|tray|cascade',
        ), 'condition': ('箱体|housing|wrongrole',)}
        primary = lexicon.Lexicon(native)
        expected = {('enclosure',): ('object', 0)}
        for groups in (terms, {d: reversed(groups) for d, groups in terms.items()}):
            self.assertEqual(lexicon._overlap(native, groups, primary), expected)
        self.assertNotIn('enclosure', primary.index)

    def test_public_supplements_match_only_complete_clauses(self):
        self.assertEqual({''.join(form) for form in lexicon._secondary.extra},
                         {'stock', 'cancelled', '标定'})
        for query, text in [
            ('stock shortage', '存货短缺。'),
            ('库存短缺', 'Noted. Stock shortage.'),
            ('cancelled purchase order', '补充记录。撤销采购单。'),
            ('标定变频器', 'Calibrate the variable frequency drive.'),
            ('sensor calibration', '传感器标定。'),
            ('A1 inventory', 'A1 stock'),
        ]:
            with self.subTest(query=query):
                rows = {'n': dict(note(), title='', body=text)}
                self.assertFalse(lexicon._primary.candidates(query, rows))
                self.assertEqual(lexicon.candidates(query, rows), ['n'])

    def test_no_fragments_or_inferred_supplements(self):
        for query, texts in [
            ('A1 inventory', ['A1 stock price target', 'old A1 stock', 'A2 stock', 'A1 stocks',
                              'Unless approved, A1 stock', 'A1 stock, price target']),
            ('calibrate', ['标定', '目标定价']),
            ('sensor calibration', ['传感器目标定价', '传感器[excluded]标定', '传感器。标定', '传感器\n标定',
                                    '精密传感器标定', '如果获批，传感器标定', '传感器标定，尚未执行',
                                    '传感器标定' + ' ' * 81 + '完成']),
            ('sterile sensor calibration', ['传感器标定']),
            ('unknown inventory', ['unknown stock']),
        ]:
            with self.subTest(query=query):
                rows = {str(i): dict(note(str(i)), title='', body=t) for i, t in enumerate(texts)}
                self.assertEqual(lexicon.candidates(query, rows), [])
        self.assertFalse(lexicon.candidates('sensor calibration', {'n': dict(note(), title='传感器', body='标定')}))

    def test_primary_hit_prevents_supplementary_scan(self):
        rows = {'n': dict(note(), body='传感器校准'), 'extra': dict(note('extra'), body='传感器标定')}
        with patch.object(lexicon._secondary, 'candidates', side_effect=AssertionError('unnecessary fallback')):
            self.assertEqual(lexicon.candidates('sensor calibration', rows), ['n'])

    def test_secondary_preserves_its_existing_order(self):
        rows = {'a': dict(note('a'), body='Calibrate variable frequency drive.'),
                'b': dict(note('b'), body='Calibrate variable frequency drive?')}
        self.assertEqual(lexicon.candidates('标定变频器', rows), ['b', 'a'])


class GlossarySearch(TestCase):
    query, phrase = 'cancellation of purchase order', '撤销采购单'
    setUp = fixtures.Refactor.setUp
    state, save = fixtures.Refactor.state, fixtures.Refactor.save
    read, accept = fixtures.Refactor.read, fixtures.Refactor.accept

    def prepare(self):
        self.save([
            dict(note(), body=self.phrase, parent='parent'),
            dict(note('parent'), body='周五碰面'),
            dict(note('manual'), body=self.phrase, wiki=True),
            dict(note('later'), body=self.phrase, day='2099-01-01'),
            dict(note('foreign', '海桥'), body=self.phrase),
        ])

    def session(self, **bounds):
        scope = work_memory.Scope.parse(dict(project='星桥', **bounds))
        return work_memory.EvidenceSession(server, scope, self.state()['rev'])

    def lookup(self, **bounds):
        return self.read('memory.search', dict(query=self.query), **bounds)

    def test_multiword_terminology_reader_and_lexical_fallback(self):
        body = '交期尚未确认。'
        self.save([dict(note(), body=body), dict(note('literal'), body='delivery date'),
                   dict(note('outside', '海桥'), body=body)])
        for bounds in ({}, dict(validOn='2026-04-08', knownAt=stamp(8))):
            for separator in TERM_SEPARATORS:
                query = 'delivery' + separator + 'date'
                for enabled in (True, False):
                    with self.subTest(bounds=bounds, query=query, enabled=enabled):
                        self.config['LOCAL_TERMS'] = enabled
                        session = self.session(**bounds)
                        packet = tools.Reader(session, question=query).respond('look_up', dict(query=query))
                        rows = {row['id']: row for row in packet['records']}
                        self.assertEqual(set(rows), {'literal', 'n'} if enabled else {'literal'})
                        self.assertEqual(session.query_confirmed, set(rows))
                        self.assertEqual(rows['literal']['ranks']['lexical'], 1)
                        if enabled:
                            self.assertEqual(rows['n']['ranks'], {'terminology': 2})
                            self.assertEqual(rows['n']['body'], body)
                            self.assertEqual(rows['n']['citation'], dict(id='n', line=1))
                        else:
                            self.assertEqual(rows['literal']['ranks'], {'lexical': 1})

    def test_named_alias_is_independent_of_term_separators(self):
        quote = '晨露简称 Delivery Date。'
        self.save([dict(note(), body=quote), dict(note('other'), body='晨露')])
        self.accept(dict(subject='晨露', predicate='alias', object='Delivery Date',
                         quote=quote, valid_from='2026-04-08'))
        for enabled in (True, False):
            self.config['LOCAL_TERMS'] = enabled
            for bounds in ({}, dict(validOn='2026-04-08', knownAt=stamp(8))):
                with self.subTest(enabled=enabled, bounds=bounds):
                    session = self.session(**bounds)
                    def aliases(query):
                        return work_memory.alias_matches(session.rows, session.visible, query, session.when)
                    self.assertIn('other', aliases('Delivery Date'))
                    self.assertEqual(aliases('Delivery—Date'), [])
                    self.assertFalse(work_memory.AnswerEvidence(session, 'Delivery—Date').targets)

    def test_multiword_terminology_reader_keeps_source_spelling(self):
        for separator in TERM_SEPARATORS:
            body = 'delivery' + separator + 'date'
            self.save([dict(note(), body=body)])
            for bounds in ({}, dict(validOn='2026-04-08', knownAt=stamp(8))):
                with self.subTest(separator=separator, bounds=bounds):
                    session = self.session(**bounds)
                    packet = tools.Reader(session, question='交期').respond('look_up', dict(query='交期'))
                    row, = packet['records']
                    self.assertEqual((row['body'], row['ranks']), (body, {'terminology': 1}))
                    self.assertEqual(session.query_confirmed, {'n'})

    def test_anchored_past_tense_in_both_directions(self):
        for english, chinese, wrong in [
            ('submitted service ticket', '提交工单', ['submited service ticket', 'submiting service ticket']),
            ('stirred buffer solution', '搅拌缓冲液', ['stired buffer solution', 'stiring buffer solution']),
        ]:
            for query, body in [(english, chinese), (chinese, english)]:
                self.save([dict(note(), body=body)])
                for bounds in ({}, dict(validOn='2026-04-08', knownAt=stamp(8))):
                    with self.subTest(query=query, bounds=bounds):
                        packet = tools.Reader(self.session(**bounds)).respond('look_up', dict(query=query))
                        self.assertEqual([(r['body'], r['ranks']) for r in packet['records']],
                                         [(body, {'glossary': 1})])
                        self.assertIn('caution', packet)
                        if body == chinese:
                            for typo in wrong:
                                self.assertFalse(self.session(**bounds).lookup(typo), typo)

    def test_corrected_past_checks_the_target_after_modifiers(self):
        modifiers = ['', 'confidential ', 'approved ', 'the confidential ']
        self.save([dict(note(), body='Report submitted delayed.'),
                   *[dict(note(str(i)), body=f'Manager submitted {m}test report.')
                     for i, m in enumerate(modifiers)]])
        for bounds in ({}, dict(validOn='2026-04-08', knownAt=stamp(8))):
            with self.subTest(bounds=bounds):
                reader = tools.Reader(self.session(**bounds))
                self.assertFalse(reader.respond('look_up', dict(query='提交经理'))['records'])
                packet = reader.respond('look_up', dict(query='提交报告'))
                self.assertEqual([(r['id'], r['ranks']) for r in packet['records']], [('n', {'glossary': 1})])

    def test_whole_statement_or_denial_survives_newer_mentions(self):
        for query, originals, mentions in [
            ('print invoice', ['已打印发票。', '尚未打印发票。'],
             ['打印发票？', '请勿打印发票。', '如批准，打印发票。', '正在打印发票。', '再次打印发票。', '打印发票仅为演练。']),
            ('归档会议纪要', ['Archived the meeting minutes.', 'Did not archive meeting minutes.'],
             ['Archive meeting minutes?', 'Do not archive meeting minutes.', 'If approved, archive meeting minutes.',
              'Archive meeting minutes again.', 'Archive meeting minutes. Exercise only.', 'Please archive meeting minutes.']),
        ]:
            for original in originals:
                self.save([dict(note(), day='2026-04-05', body=original),
                           *[dict(note(str(i)), body=text) for i, text in enumerate(mentions)]])
                for bounds in ({}, dict(validOn='2026-04-08', knownAt=stamp(8))):
                    with self.subTest(original=original, bounds=bounds):
                        result = tools.Reader(self.session(**bounds)).respond('look_up', dict(query=query))
                        self.assertEqual([r['id'] for r in result['records']], ['n', '5', '4', '3', '2', '1'])
                        hit = result['records'][0]
                        self.assertEqual((hit['body'], hit['ranks']), (original, {'glossary': 1}))
                        self.assertIn('caution', result)

    def test_explicit_action_names_do_not_make_english_progressives_whole(self):
        for query, whole, others in [
            ('打印发票', 'Printing invoices', ['Was printing invoices', 'Is printing invoices',
                                             'Has been printing invoices', 'Are printing invoices']),
            ('发票打印', 'Invoice was printed', ['Invoice is printing']),
            ('发票已批准', 'The invoice was approved', ['Is the invoice approved']),
        ]:
            with self.subTest(query=query):
                rows = {str(i): dict(note(str(i)), title='', body=body)
                        for i, body in enumerate([whole, *others])}
                self.assertEqual(lexicon.candidates(query, rows), ['0', *sorted(set(rows) - {'0'}, reverse=True)])

    def test_filtered_glossary_preserves_sources_and_suppresses_context(self):
        self.save([dict(note('z'), body='上传附件。'), dict(note('b'), body='上载附件。'),
                   dict(note('a'), body='上载附件。'), dict(note('near'), body='旁边记录')])
        with server.db() as db:
            fts = mem.has_fts(db)
        for bounds in ({}, dict(validOn='2026-04-08', knownAt=stamp(8))):
            for keep in ([], ['b', 'a']):
                for indexed in ({False, True} if fts and not bounds else {False}):
                    with self.subTest(bounds=bounds, keep=keep, indexed=indexed):
                        s = self.session(ids=['z', 'near', *keep], **bounds)
                        with patch.object(mem, 'has_fts', return_value=indexed):
                            hit, = s.lookup('上传')
                            self.assertEqual(hit['ranks'], {'lexical': 1})
                            reader = tools.Reader(s)
                            packet = reader.respond('look_up', dict(query='upload attachment'))
                        self.assertEqual([(r['id'], r['ranks']) for r in packet['records']],
                                         [(key, {'glossary': i}) for i, key in enumerate(keep, 1)])
                        self.assertEqual(s.used['z'], hit)
                        self.assertNotIn('contextRecords', packet)
                        self.assertEqual(s.audit[-1]['sources'], sorted(keep))
                        self.assertNotIn('contextSources', s.audit[-1])
                        self.assertNotIn('near', s.used)
                        # A later unrelated lookup can still offer context.
                        self.assertIn('contextRecords', reader.respond('look_up', dict(query='unrelated')))

    def test_protected_fields_consume_neither_promotion(self):
        self.save([dict(note('z'), title='首条', body='已打印发票。'),
                   dict(note('y'), body='正在打印发票。'), dict(note('x'), body='仍未打印发票。'),
                   dict(note('w'), body='打印发票。'), dict(note('zz'), title='首条', body='未打印发票。'),
                   dict(note('near'), body='旁边记录')])
        query = 'print invoice'
        for bounds in ({}, dict(knownAt=stamp(8), validOn='2026-04-08')):
            with self.subTest(bounds=bounds):
                s = self.session(**bounds)
                prior = s.lookup('首条')
                packet = tools.Reader(s).respond('look_up', dict(query=query))
                self.assertEqual([(r['id'], r['ranks']) for r in packet['records']],
                                 [('x', {'glossary': 1}), ('w', {'glossary': 2}), ('y', {'glossary': 3})])
                self.assertEqual(lexicon.candidates(query, s.visible, protected={'z','zz'}), ['x', 'w', 'zz', 'z', 'y'])
                self.assertNotIn('contextRecords', packet)
                self.assertNotIn('contextSources', s.audit[-1])
                s.seed(query, 'decision', False)
                self.assertIn(work_memory.FILTERED_GLOSSARY, s.steps[-1]['tool'])
                self.assertNotIn('recent', str(s.steps))
                self.assertEqual([s.used[r['id']] for r in prior], prior)
                self.assertNotIn('near', s.used)

    def test_possible_counterevidence_and_older_statement_both_survive_limit(self):
        for query, original, denial, mention in [
            ('print invoice', '已打印发票。', '并没有打印发票。', '打印发票？'),
            ('print invoice', '已打印发票。', '还没有打印发票。', '正在打印发票。'),
            ('打印发票', 'Printed the invoice.', 'Have never printed the invoice.', 'Print invoice?'),
            ('打印发票', 'Printed invoices.', 'No printed invoices.', 'Please print invoices.'),
        ]:
            self.save([dict(note('a'), body=original, day='2026-04-05'), dict(note('b'), body=denial),
                       *[dict(note(k), body=mention) for k in 'cdefgh']])
            for bounds in ({}, dict(knownAt=stamp(8), validOn='2026-04-08')):
                with self.subTest(denial=denial, bounds=bounds):
                    s = self.session(**bounds)
                    packet = tools.Reader(s).respond('look_up', dict(query=query))
                    self.assertEqual([r['id'] for r in packet['records']], list('bahgfe'))
                    self.assertEqual([r['body'] for r in packet['records'][:2]], [denial, original])
                    self.assertTrue(all(work_memory.navigation_only(r) for r in packet['records']))
                    self.assertIn('caution', packet)
                    self.assertNotIn('contextRecords', packet)
                    self.assertNotIn('recent', str(s.steps))

    def test_complete_denial_beats_weak_or_unrelated_negation(self):
        for query, denial, statement, weak, unrelated, mention in [
            ('print invoice', '尚未打印发票。', '已打印发票。', '还没有打印发票。', '打印发票。明天不开会。', '打印发票？'),
            ('打印发票', 'Did not print invoices.', 'Printed invoices.', 'No printed invoices.',
             'Print invoices, no rush.', 'Print invoices?'),
        ]:
            self.save([dict(note(k), body=text) for k, text in zip(
                'abcdefgh', [denial, mention, mention, mention, statement, weak, unrelated, mention])])
            for bounds in ({}, dict(knownAt=stamp(8), validOn='2026-04-08')):
                for ids, expected in [('abcdefgh', 'aehgfd'), ('bcdefgh', 'fehgdc'), ('bcdegh', 'ehgdcb')]:
                    with self.subTest(query=query, bounds=bounds, ids=ids):
                        s = self.session(ids=list(ids), **bounds)
                        packet = tools.Reader(s).respond('look_up', dict(query=query))
                        self.assertEqual([r['id'] for r in packet['records']], list(expected))
                        self.assertIn('caution', packet)

    def test_filtered_glossary_never_retries_supplements_or_seeds_other_records(self):
        self.save([dict(note(), title='首条', body='校准变频器。'),
                   dict(note('extra'), body='标定变频器。'), dict(note('near'), body='旁边记录'),
                   dict(note('other'), body='校准变频器。')])
        query = 'calibrate variable frequency drive'
        for role in ('research', 'decision'):
            for keep in ([], ['other']):
                with self.subTest(role=role, keep=keep):
                    s = self.session(ids=['n', 'extra', 'near', *keep])
                    s.lookup('首条')
                    with patch.object(lexicon._secondary, 'candidates', side_effect=AssertionError('retry')):
                        s.seed(query, role, False)
                    self.assertEqual(set(s.used), {'n', *keep})
                    self.assertEqual(s.used['n']['ranks'], {'lexical': 1})
                    self.assertEqual(len(s.steps), 2)
                    self.assertIn(work_memory.FILTERED_GLOSSARY, s.steps[-1]['tool'])
        for enabled, query in [(False, query), (True, 'unrelated')]:
            self.config['LOCAL_TERMS'] = enabled
            s = self.session()
            s.lookup('首条')
            s.seed(query, 'research', False)
            self.assertIn('recent', s.steps[-1]['tool'])

    def test_open_then_rank_and_delayed_glossary_cannot_erase_evidence(self):
        quote = '附件简称 ATX。'
        body = '上传附件。' + '记录' * 800
        self.save([dict(note(), body=body), dict(note('def'), body=quote)])
        self.accept(dict(subject='附件', predicate='alias', object='ATX', quote=quote,
                         valid_from='2026-04-08'), key='def')
        for bounds in ({}, dict(validOn='2026-04-08', knownAt=stamp(8))):
            for query, channel in [('上传附件', 'lexical'), ('上传ATX', 'aliasLead')]:
                with self.subTest(bounds=bounds, channel=channel):
                    ids = ['n'] if channel == 'lexical' else ['n', 'def']
                    s = self.session(ids=ids, **bounds)
                    s.open('n')
                    # A concurrent lookup finishes searching before the stronger result is offered.
                    pending, methods = s.search('upload attachment', False, 6)
                    self.assertEqual([r['ranks'] for r in pending], [{'glossary': 1}])
                    hit, = s.lookup(query)
                    self.assertTrue(hit['truncated'])
                    self.assertEqual(s.used['n']['body'], body)
                    self.assertEqual(s.used['n']['ranks'], {channel: 1})
                    if channel == 'aliasLead':
                        self.assertEqual(s.used['n']['aliasBasis'], hit['aliasBasis'])
                    retained = dict(s.used['n'])
                    self.assertFalse(s.offer(pending, ' + '.join(methods)))
                    s.open('n')
                    self.assertFalse(s.lookup('upload attachment'))
                    self.assertEqual(s.used['n'], retained)

    def test_delayed_glossary_filters_before_ranking_and_context(self):
        decision = '决定周五开会。'
        self.save([dict(note('z'), body='上传附件。'), dict(note('b'), body='上载附件。'),
                   dict(note('near'), body=decision,
                        decisions=[dict(quote=decision, version=1, state='confirmed')])])
        query = 'upload attachment'
        for bounds in ({}, dict(validOn='2026-04-08', knownAt=stamp(8))):
            for keep in ([], ['b']):
                for caller in ('decision', 'reader'):
                    with self.subTest(bounds=bounds, keep=keep, caller=caller):
                        s = self.session(ids=['z', 'near', *keep], **bounds)
                        pending = s.search(query, False, 6)
                        self.assertEqual([r['id'] for r in pending[0]], ['z', *keep])
                        hit, = s.lookup('上传')
                        # Resume the first search after a stronger result has been offered.
                        with patch.object(s, 'search', return_value=pending):
                            if caller == 'decision':
                                s.seed(query, 'decision', False)
                            else:
                                packet = tools.Reader(s).respond('look_up', dict(query=query))
                                self.assertNotIn('contextRecords', packet)
                                self.assertEqual(s.audit[-1]['sources'], keep)
                                self.assertEqual([r['ranks'] for r in packet['records']], [{'glossary': 1}] * len(keep))
                        self.assertEqual(s.used['z'], hit)
                        self.assertEqual(set(s.used), {'z', *keep})
                        self.assertEqual(len(s.steps), 2)
                        self.assertEqual(s.steps[-1], dict(tool=work_memory.FILTERED_GLOSSARY, count=len(keep)))
                        if keep:
                            self.assertEqual(s.used['b']['ranks'], {'glossary': 1})
                            self.assertEqual(pending[0][1]['ranks'], {'glossary': 2})

    def test_lookup_context_uses_its_own_step_across_readers(self):
        quote = '附件简称 ATX。'
        self.save([dict(note(), body='上传附件。'), dict(note('def'), body=quote),
                   dict(note('open'), body='独立记录'), dict(note('near'), body='旁边记录')])
        self.accept(dict(subject='附件', predicate='alias', object='ATX', quote=quote,
                         valid_from='2026-04-08'), key='def')
        for query, restricted in [('upload attachment', True), ('上传ATX', True), ('unrelated', False)]:
            for direct in (True, False):
                with self.subTest(query=query, direct=direct):
                    s = self.session()
                    first, second = tools.Reader(s), tools.Reader(s)
                    if query == 'upload attachment':
                        s.lookup('上传')
                    packet = tools.packet
                    def interleave(*args):
                        if direct:
                            s.open('open')
                        else:
                            second.invoke('open_record', dict(id='open'))
                        return packet(*args)
                    with patch.object(tools, 'packet', side_effect=interleave):
                        value = first.respond('look_up', dict(query=query))
                    self.assertEqual('contextRecords' in value, not restricted)
                    self.assertEqual('near' in s.used, not restricted)
                    self.assertEqual('contextSources' in s.audit[0], not restricted)
                    if not direct:
                        self.assertNotIn('contextSources', s.audit[1])

    def test_adjacent_context_stays_with_the_call_that_requested_it(self):
        self.save([dict(note(), body='整理会议纪要'), dict(note('hit'), body='附件'),
                   dict(note('near'), body='旁边记录')])
        self.accept(dict(self.phase, predicate='task', object='整理会议纪要', quote='整理会议纪要'))
        for tool in ('tasks', 'timeline_query'):
            with self.subTest(tool=tool):
                s = self.session()
                first, second = tools.Reader(s), tools.Reader(s)
                packet = tools.packet
                def interleave(*args):
                    second.invoke('look_up', dict(query='附件'))
                    return packet(*args)
                with patch.object(tools, 'packet', side_effect=interleave):
                    result = first.respond(tool, {})
                self.assertEqual([r['id'] for r in result['contextRecords']], ['near'])
                original, lookup = s.audit
                self.assertEqual(original['sources'], ['n'])
                self.assertEqual(original.get('contextSources'), ['near'])
                self.assertEqual(lookup['sources'], ['hit'])
                self.assertNotIn('contextSources', lookup)

    def test_one_complete_lead_only_after_partial_lexical_hits(self):
        self.save([dict(note('x'), body='attachment preview'),
                   dict(note('y'), body='upload log'),
                   dict(note(), body='上传附件。', parent='parent'),
                   dict(note('parent'), body='单独记录'),
                   dict(note('older'), day='2026-04-07', body='上传附件。'),
                   dict(note('wiki'), body='上传附件。', wiki=True),
                   dict(note('later'), day='2099-01-01', body='上传附件。'),
                   dict(note('outside', '海桥'), body='上传附件。')])
        query = 'upload attachment'
        for bounds in ({}, dict(knownAt=stamp(8), validOn='2026-04-08')):
            with self.subTest(bounds=bounds):
                session = self.session(**bounds)
                self.config['LOCAL_TERMS'] = False
                base, methods = session.search(query, False, 6)
                self.assertEqual([(r['id'], r['ranks']) for r in base],
                                 [('y', {'lexical': 1}), ('x', {'lexical': 2})])
                self.config['LOCAL_TERMS'] = True
                self.assertEqual(session.search(query, False, 2), (base, methods))
                self.assertEqual(session.search(query, False, 1), (base[:1], methods))
                hits, actual = session.search(query, False, 6)
                self.assertEqual(hits[:-1], base)
                self.assertEqual(actual, methods + ['Glossary leads'])
                self.assertEqual((hits[-1]['id'], hits[-1]['ranks']), ('n', {'glossary': 1}))
                self.assertEqual(self.session(ids=['x','y'], **bounds).search(query, False, 6)[0], base)
                session.open('n')
                self.assertEqual(session.lookup(query)[-1]['id'], 'n')
                opened, = session.open('n')
                self.assertEqual(opened['ranks'], {'glossary': 1})
                self.check_claim(session, '已上传附件', {'quote': '上传附件。'}, False)
                self.check_claim(session, '上传附件。', {'quote': '上传附件。'}, True)

    def test_fill_keeps_a_current_denial_as_one_verbatim_lead(self):
        for query, partial, positive, denial in [
            ('upload attachment', 'upload preview', '上传附件。', '复核；尚未上传附件。'),
            ('测量样品', '样品记录', 'Measure sample.', 'Did not measure sample. Check again.'),
            ('提交工单', '提交计划', 'Submit service ticket.', 'Didn’t submit service ticket.'),
            ('申请预算', '申请计划', 'Apply for budget.', 'Did not apply for budget.'),
        ]:
            self.save([dict(note('x'), body=partial), dict(note('z'), body=positive),
                       dict(note(), body=denial), dict(note('outside', '海桥'), body=denial)])
            for bounds in ({}, dict(knownAt=stamp(8), validOn='2026-04-08')):
                with self.subTest(query=query, bounds=bounds):
                    session = self.session(**bounds)
                    self.assertEqual([r['id'] for r in session.search(query, False, 1)[0]], ['x'])
                    packet = tools.Reader(session).respond('look_up', dict(query=query))
                    self.assertEqual([(r['id'], r['ranks']) for r in packet['records']],
                                     [('x', {'lexical': 1}), ('n', {'glossary': 1})])
                    self.assertIn('caution', packet)
                    self.assertEqual(session.open('n')[0]['body'], denial)
                    self.check_claim(session, positive, dict(quote=denial), False)
                    self.check_claim(session, denial, dict(quote=denial), True)
                    self.assertEqual([r['id'] for r in self.session(ids=['x', 'n'], **bounds).lookup(query)],
                                     ['x'])

    def test_fill_denial_respects_both_time_axes_and_newer_statements(self):
        query = '提交报告'
        rows = [dict(note('x'), body='提交计划', day='2026-04-06'),
                dict(note('z'), body='Submit report.', day='2026-04-07')]
        self.save(rows)
        self.clock.return_value = stamp(9)
        rows.append(dict(note(), body="Didn't submit report."))
        self.save(rows)
        for known, valid, expected in [(8, 8, 'z'), (9, 7, 'z'), (9, 8, 'n')]:
            session = self.session(knownAt=stamp(known), validOn=f'2026-04-{valid:02d}')
            self.assertEqual([r['id'] for r in session.lookup(query)], ['x', expected])
        self.assertEqual([r['id'] for r in self.session().lookup(query)], ['x', 'n'])
        self.clock.return_value = stamp(10)
        self.save(rows + [dict(note('latest'), body='Submit report.', day='2026-04-09')])
        self.assertEqual([r['id'] for r in self.session().lookup(query)], ['x', 'latest'])

    def test_fill_denial_requires_an_explicit_matching_clause(self):
        for query, positive, texts in [
            ('upload attachment', '上传附件', ['未上传报告。上传附件吗？', '如果未上传附件', '请勿上传附件',
                                            '未上传附件？', '未上传。附件', '未上传\n附件', '未附件上传',
                                            '未上传附件A1', '未上传附件。[excluded]', '未upload attachment']),
            ('提交报告', 'Submit report', ['Do not submit report', 'Never submit report', 'Did not submit report?',
                                        'Did not submit the report', 'Did not submit. Report', 'Did not\nsubmit report',
                                        'Did not submission report', 'Did not submitting report', 'Did not 提交报告',
                                        'Did not submitted report', 'Never submitted report']),
            ('投标报告', 'Bid submission report', ['Did not bid submission report']),
        ]:
            for text in texts:
                with self.subTest(text=text):
                    rows = [dict(note('yes'), body=positive, day='2026-04-07'), dict(note(), body=text)]
                    self.assertEqual(lexicon.fill(query, {}, rows), 'yes')

    def test_fill_preserves_previous_lexical_and_alias_evidence(self):
        quote = '附件简称 ATX。'
        self.save([dict(note('x'), body='upload preview'), dict(note(), body='上传附件。'),
                   dict(note('def'), body=quote)])
        self.accept(dict(subject='附件', predicate='alias', object='ATX', quote=quote,
                         valid_from='2026-04-08'), key='def')
        for bounds in ({}, dict(knownAt=stamp(8), validOn='2026-04-08')):
            for first, channel in [('上传附件', 'lexical'), ('上传ATX', 'aliasLead')]:
                with self.subTest(bounds=bounds, first=first):
                    ids = ['x', 'n'] if channel == 'lexical' else ['x', 'n', 'def']
                    session = self.session(ids=ids, **bounds)
                    hit, = session.lookup(first)
                    self.assertEqual((hit['id'], hit['ranks']), ('n', {channel: 1}))
                    previous = dict(session.used['n'])
                    self.assertEqual([r['id'] for r in session.lookup('upload attachment')], ['x'])
                    self.assertEqual(session.used['n'], previous)

    def test_fill_requires_one_project_same_order_and_citable_field(self):
        self.save([dict(note('x'), body='upload preview'),
                   dict(note('contrary'), title='上传附件', body='尚未执行'),
                   dict(note('reverse'), body='附件上传。'),
                   dict(note('other', '海桥'), body='上传附件。')])
        for bounds in ({}, dict(knownAt=stamp(8), validOn='2026-04-08')):
            for project in ('星桥', None):
                with self.subTest(bounds=bounds, project=project):
                    rows = self.read('memory.search', dict(query='upload attachment'), project=project, **bounds)
                    self.assertEqual([r['id'] for r in rows], ['x'])

    def test_fill_requires_a_complete_pair_on_both_sides(self):
        self.save([dict(note('partial'), body='upload preview'),
                   dict(note('fields'), title='上传', body='附件'),
                   *[dict(note(str(i)), body=text) for i, text in enumerate([
                       '上传。附件', '上传\n附件', '上传[excluded]附件', '上传附件。[excluded]',
                       '尚未上传附件', '如果批准，上传附件', '上传附件？', '上传附件?',
                       '已上传附件', '正在上传附件', '上传附件了', '上传的附件', '上传附件，待审批',
                       '上传附件A1', '上传附件和发票', '上传附件。' + '记录' * 800])]])
        self.assertEqual([r['id'] for r in self.session().search('upload attachment', False, 6)[0]],
                         ['partial'])
        self.save([dict(note('partial'), body='upload preview'), dict(note(), body='上传附件。'),
                   dict(note('state'), body='上传已批准'), dict(note('online'), body='在线上传'),
                   dict(note('damaged'), body='上传破损'), dict(note('timeout'), body='上传超时'),
                   dict(note('late'), body='上传延迟'), dict(note('fault'), body='上传故障'),
                   dict(note('outage'), body='上传网络中断')])
        session = self.session()
        for query in ('upload', 'upload approved', 'upload online', 'upload attachment?',
                      'upload delayed', 'upload damaged', 'upload timed out',
                      'upload malfunction', 'upload network outage',
                      'if upload attachment', 'do not upload attachment',
                      'upload the attachment', 'upload and attachment', 'urgent upload attachment',
                      'upload attachment A1', 'upload attachment completed', 'upload attachment' + ' '*80):
            with self.subTest(query=query):
                self.assertEqual([r['id'] for r in session.search(query, False, 6)[0]], ['partial'])
        self.save([dict(note('partial'), body='attachment preview'), dict(note(), body='上传附件。'),
                   dict(note('frozen'), body='附件冻结')])
        for query in ('frozen attachment', 'uploaded attachment'):
            with self.subTest(query=query):
                self.assertEqual([r['id'] for r in self.session().search(query, False, 6)[0]], ['partial'])

    def test_complete_hits_and_other_channels_prevent_fill(self):
        for full in ('upload attachment', 'upload the 附件', 'attachment and upload'):
            with self.subTest(full=full):
                self.save([dict(note('existing'), body=full), dict(note(), body='上传附件。')])
                self.assertEqual([r['id'] for r in self.session().search('upload attachment', False, 6)[0]],
                                 ['existing'])
        self.save([dict(note('x'), body='upload preview', parent='parent'),
                   dict(note('parent'), body='登记'), dict(note(), body='上传附件。')])
        hits, _ = self.session().search('upload attachment', False, 6)
        self.assertEqual([(h['id'], h['ranks']) for h in hits], [('x', {'lexical': 1}), ('parent', {'relation': 1})])
        quote = '云端简称 upload。'
        self.save([dict(note('def'), body=quote), dict(note('x'), body='upload preview'),
                   dict(note(), body='上传附件。')])
        self.accept(dict(subject='云端', predicate='alias', object='upload', quote=quote,
                         valid_from='2026-04-08'), key='def')
        self.assertEqual(self.session().search('upload attachment', False, 6), ([], [work_memory.QUALIFIED]))

    def test_fill_replays_only_original_primary_concepts(self):
        self.save([dict(note('x'), body='样品记录'), dict(note(), body='Measure sample.'),
                   dict(note('partial'), body='calibration data'), dict(note('extra'), body='变频器标定。')])
        self.clock.return_value = stamp(9)
        self.save([dict(note('x'), body='样品记录'), dict(note(), body='Measure pressure.')])
        self.assertEqual([r['id'] for r in self.session().search('测量样品', False, 6)[0]], ['x'])
        before = self.session(knownAt=stamp(8))
        with patch.object(mem, 'search', side_effect=AssertionError('live search')):
            self.assertEqual([r['id'] for r in before.search('测量样品', False, 6)[0]], ['x', 'n'])
            self.assertEqual([r['id'] for r in before.search('variable frequency drive calibration', False, 6)[0]],
                             ['partial'])

    def test_supplements_remain_scoped_navigation_leads(self):
        self.save([dict(note(), body=self.phrase), dict(note('foreign', '海桥'), body=self.phrase)])
        query = 'cancelled purchase order'
        for bounds in ({}, dict(validOn='2026-04-08', knownAt=stamp(8))):
            with self.subTest(bounds=bounds):
                self.config['LOCAL_TERMS'] = True
                session = self.session(**bounds)
                result = tools.Reader(session).respond('look_up', dict(query=query))
                hit, = result['records']
                self.assertEqual((hit['id'], hit['ranks']), ('n', {'glossary': 1}))
                self.assertIn('caution', result)
                self.check_claim(session, '采购单已撤销', {'quote': self.phrase}, False)
                self.check_claim(session, self.phrase, {'quote': self.phrase}, True)
                self.config['LOCAL_TERMS'] = False
                self.assertFalse(self.read('memory.search', dict(query=query), **bounds))

    def test_supplements_never_displace_qualified_alias_hits(self):
        quote = '雾松仪简称 QX9。'
        newer = [dict(note('new' + str(i)), body='雾松仪标定。') for i in range(7)]
        newer += [dict(note('split'), body='雾松仪标定尚未更换过滤器。'),
                  dict(note('same'), body='QX9 标定。')]
        self.save([dict(note('def'), body=quote),
                   dict(note('old'), day='2026-04-05', body='雾松仪校准。'),
                   dict(note('negative'), day='2026-04-06', body='雾松仪校准尚未执行。'),
                   dict(note('translation'), day='2026-04-07', body='QX9 校准。'),
                   dict(note('direct'), day='2026-04-05', body='QX9 calibration'), *newer])
        alias, = self.accept(dict(subject='雾松仪', predicate='alias', object='QX9',
                                  valid_from='2026-04-08', quote=quote), key='def')
        args = dict(query='QX9 calibration')
        for bounds in ({}, dict(validOn='2026-04-08', knownAt=stamp(8))):
            with self.subTest(bounds=bounds):
                hits = self.read('memory.search', args, **bounds)
                self.assertEqual([(h['id'], h['ranks']) for h in hits], [
                    ('direct', {'lexical': 1}), ('translation', {'glossary': 1}),
                    ('negative', {'aliasLead': 1}), ('old', {'aliasLead': 2})])
                self.assertEqual(hits[-1]['aliasBasis']['fact'], alias['id'])
                self.assertEqual(hits[-2]['body'], '雾松仪校准尚未执行。')
                for key in ('new0', 'same', 'split'):
                    self.assertFalse(self.read('memory.search', args, ids=['def', key], **bounds))

    def test_single_letter_designator_is_not_an_article(self):
        for query, answer, nearby in [
            ('A型叉车', 'A型forklift', ['B型forklift', '型forklift']),
            ('叉车 A', 'forklift A', ['forklift B', 'forklift', 'forklift A9']),
            ('钻头 A', 'drill bit A', ['drill bit B', 'drill bit']),
            ('replace a drill bit', '更换钻头', ['更换砂轮']),
        ]:
            with self.subTest(query=query):
                rows = {str(i): dict(note(str(i)), body=t) for i, t in enumerate([answer, *nearby])}
                self.assertEqual(lexicon.candidates(query, rows), ['0'])

    def test_action_target_not_the_actor(self):
        for query, hits, misses in [
            ('replace supplier', ['更换供应商', '未更换供应商'], ['供应商更换零件', '供应商已更换齿轮', '供应商更换液压阀']),
            ('更换供应商', ['replace supplier', 'supplier was replaced', 'did not replace supplier'],
             ['supplier replaced the pump', 'the supplier replaced a gear', 'supplier replaced the hydraulic valve']),
            ('replace pump', ['供应商更换泵'], ['供应商更换零件']),
        ]:
            with self.subTest(query=query):
                rows = {str(i): dict(note(str(i)), body=t) for i, t in enumerate(hits + misses)}
                self.assertCountEqual(lexicon.candidates(query, rows), [str(i) for i in range(len(hits))])

    def test_public_terms_keep_both_object_and_action(self):
        for query, target, nearby in [
            ('lubrication of gears', '润滑齿轮', ['轴承润滑', '更换齿轮']),
            ('归档会议纪要', 'archive meeting minutes', ['archive agenda', 'meeting minutes']),
            ('更换钻头', 'replacement of drill bit', ['replace grinding wheel', 'repair drill bits']),
            ('upload attachment', '上传附件', ['下载附件', '上传文档']),
        ]:
            with self.subTest(query=query):
                self.save([dict(note(str(i)), body=text) for i, text in enumerate([target, *nearby])])
                for bounds in ({}, dict(validOn='2026-04-08')):
                    row, = self.read('memory.search', dict(query=query), **bounds)
                    self.assertEqual((row['body'], row['ranks']), (target, {'glossary': 1}))

    def test_weak_hit_is_scoped_and_keeps_only_original_evidence(self):
        self.prepare()
        for bounds in ({}, dict(validOn='2026-04-08'), dict(knownAt=stamp(8))):
            with self.subTest(bounds=bounds):
                session = self.session(**bounds)
                result = tools.Reader(session).respond('look_up', dict(query=self.query))
                row, = result['records']
                self.assertEqual(row['id'], 'n')
                self.assertEqual(row['ranks'], {'glossary': 1})
                self.assertEqual(row['body'], self.phrase)
                self.assertEqual(row['citation'], dict(id='n', line=1))
                self.assertTrue(result.get('caution'))
                self.assertNotIn(self.query, str(session.sources))
                self.assertEqual(self.lookup(ids=['parent', 'manual', 'later'], **bounds), [])

    def test_future_original_is_not_adjacent_context(self):
        self.prepare()
        for bounds in ({}, dict(knownAt=stamp(8)), dict(validOn='2026-04-08')):
            with self.subTest(bounds=bounds):
                result = tools.Reader(self.session(**bounds)).respond('look_up', dict(query=self.query))
                context = result.get('contextRecords', [])
                self.assertEqual([r['id'] for r in context], ['parent'])
                self.assertNotIn('ranks', context[0])

    def test_replay_uses_only_journal_snapshot(self):
        self.save([dict(note(), body=self.phrase)])
        self.clock.return_value = stamp(9)
        self.save([dict(note(), body='更新现场安排')])
        self.assertFalse(self.lookup())
        before = self.session(knownAt=stamp(8))
        with patch.object(mem, 'search', side_effect=AssertionError('live search')), \
                patch.object(mem, 'embed', side_effect=AssertionError('encoder')) as embed:
            rows, _ = before.search(self.query, True, 2)
            embed.assert_not_called()
        self.assertEqual([(r['id'], r['body'], r['ranks']) for r in rows],
                         [('n', self.phrase, {'glossary': 1})])

    def test_disabled_or_existing_hit_never_uses_glossary(self):
        self.save([dict(note(), body=self.phrase)])
        for disabled in (False, 'off', '0'):
            self.config['LOCAL_TERMS'] = disabled
            self.assertFalse(self.lookup())
        self.config['LOCAL_TERMS'] = True
        self.assertTrue(self.lookup())
        self.save([dict(note(), body=self.phrase), dict(note('exact'), body=self.query)])
        for bounds in ({}, dict(validOn='2026-04-08')):
            with patch.object(lexicon, 'candidates', side_effect=AssertionError('unnecessary fallback')):
                row, = self.lookup(**bounds)
            self.assertEqual(row['id'], 'exact')
            self.assertIn('lexical', row['ranks'])
            self.assertNotIn('glossary', row['ranks'])

    def test_hidden_fact_never_seeds_a_glossary_hit(self):
        self.save([dict(note(), body=self.phrase + '。设备进场。')])
        self.accept(dict(self.phase, object=self.phrase, quote=self.phrase, valid_from=None))
        for bounds in ({}, dict(validOn='2026-04-08'), dict(knownAt=stamp(8))):
            self.assertFalse(self.lookup(**bounds))
            self.assertTrue(self.read('memory.search', dict(query='进场'), **bounds))

    def check_claim(self, session, text, ref, keep):
        item = dict(text=text, refs=[dict(id='n', **ref)])
        with patch.object(server, 'chat', return_value='{"verdicts":[{"index":0,"verdict":"supported"}]}'):
            result = intelligence.review(server, mem.wire(dict(items=[item])), session.sources,
                                         originals=session.allowed)
        self.assertEqual([r['text'] for r in result['items']], [text] if keep else [])
        self.assertEqual(result['omitted'], 0 if keep else 1)

    def test_glossary_requires_full_counterevidence_even_after_open(self):
        body = '尚未撤销采购单。'
        self.save([dict(note(), title='采购单', body=body)])
        session = self.session()
        reader = tools.Reader(session)
        row, = reader.respond('look_up', dict(query=self.query))['records']
        self.assertEqual(row['ranks'], {'glossary': 1})
        for expanded in (False, True):
            if expanded:
                opened, = reader.respond('open_record', dict(id='n'))['records']
                self.assertEqual(opened['body'], body)
            for text, ref, keep in [
                (body, dict(quote=body), True),
                (body, dict(line=1), True),
                ('已撤销采购单', dict(quote=body), False),
                ('撤销采购单', dict(quote='撤销采购单'), False),
                (body, dict(quote='撤销采购单'), False),
                ('采购单', dict(field='title', line=1), False),
            ]:
                with self.subTest(expanded=expanded, text=text, ref=ref):
                    self.check_claim(session, text, ref, keep)

    def test_title_only_glossary_requires_verbatim_title(self):
        title = '尚未撤销采购单。'
        self.save([dict(note(), title=title, body='')])
        session = self.session()
        row, = tools.Reader(session).respond('look_up', dict(query=self.query))['records']
        self.assertEqual(row['ranks'], {'glossary': 1})
        self.check_claim(session, title, dict(field='title', line=1), True)
        self.check_claim(session, '撤销采购单', dict(quote='撤销采购单'), False)

    def test_clipped_record_cannot_masquerade_as_whole_body(self):
        first = '撤销采购单' + '现场记录。' * 299
        body = first + '\n上述为演练，尚未执行。'
        self.save([dict(note(), body=body)])
        session = self.session()
        reader = tools.Reader(session)
        lookup = reader.respond('look_up', dict(query=self.query))
        self.assertTrue(lookup['caution'])
        short, = lookup['records']
        self.assertTrue(short['truncated'])
        self.assertEqual(short['body'], first)
        self.check_claim(session, first, dict(quote=first), False)
        expanded = reader.respond('open_record', dict(id='n'))
        self.assertEqual(expanded['caution'], lookup['caution'])
        opened, = expanded['records']
        self.assertEqual(opened['ranks'], {'glossary': 1})
        self.assertFalse(opened['truncated'])
        self.check_claim(session, first, dict(line=1), False)
        self.check_claim(session, body, dict(quote=body), True)

    def test_prior_context_cannot_bypass_the_glossary_qualifier(self):
        body = '尚未撤销采购单。'
        self.save([dict(note(), body=body), dict(note('other'), body='会议纪要')])
        session = self.session()
        reader = tools.Reader(session)
        adjacent, = reader.respond('look_up', dict(query='会议纪要'))['contextRecords']
        self.assertEqual(adjacent['id'], 'n')
        self.assertNotIn('ranks', adjacent)
        result = reader.respond('look_up', dict(query=self.query))
        self.assertTrue(result.get('caution'))
        self.assertEqual(result['records'][0]['id'], 'n')
        exposed = {r['id']: r for r in session.sources}
        self.assertEqual(exposed['n']['ranks'], {'glossary': 1})
        self.check_claim(session, '撤销采购单', dict(quote='撤销采购单'), False)
        self.check_claim(session, body, dict(quote=body), True)

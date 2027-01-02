"""Controlled Hermes responses against real SQLite, scope and tool callbacks."""
import json
import unittest
from unittest.mock import patch

import server as s
from backend import answer_types as shapes
from backend import work_memory
from tests import test_desk


DECISION = '星桥做了什么决定'
APPROVER = '是谁批准的'
QUESTION = f'{DECISION}？{APPROVER}？'
QUOTE = '星桥决定暂停试用。'
SIGNOFF = '星桥暂停试用由许工批准。'
PROOF = dict(frame=dict(op='decision'), refs=[dict(id='a', quote=QUOTE)])
PERSON = dict(text=SIGNOFF, refs=[dict(id='c', quote=SIGNOFF)])


def review(*parts, count=1):
    # A true quotation can be entirely irrelevant to the question.
    return dict(verdicts=[dict(index=i, verdict='supported') for i in range(count)],
                coverage=[dict(part=part, indices=indices) for part, indices in parts])


GAP = review((DECISION, [0]), (APPROVER, []))
COMPLETE = review((DECISION, [0]), (APPROVER, [1]), count=2)


class ReviewLoop(unittest.TestCase):
    def setUp(self):
        fixture = self.fixture = test_desk.WorkMemory()
        self.addCleanup(fixture.doCleanups)
        read = fixture.reader
        self.turns = []
        self.repair = [('open_record', dict(id='c'))]

        def reader(server, instruction, payload, schemas, invoke):
            if self.turns:
                fixture.moves = list(self.repair)
            self.turns.append((payload, invoke.__self__))
            return read(server, instruction, payload, schemas, invoke)

        fixture.reader = reader
        fixture.setUp()
        decision = dict(fixture.a, title='星桥试用决定', body=QUOTE,
                        decisions=[dict(quote=QUOTE, state='confirmed', version=1)])
        # The first search exposes a direct hit but not the signature at its end.
        signoff = dict(fixture.a, id='c', title='星桥试用决定的批准记录',
                       body='附录。' * 550 + '\n' + SIGNOFF)
        private = dict(fixture.b, title='试用决定的批准记录', body='他项批准人赵工')
        s.update(dict(rev=0, rows=[decision, signoff, private]))

    def ask(self, *responses, q=QUESTION, **bounds):
        def replies():
            for response in responses:
                if callable(response):
                    response = response()
                yield response if isinstance(response, Exception) else s.dump(response)

        self.fixture.chat.side_effect = replies()
        return s.dispatch('/agent', dict(self.fixture.ask, q=q, **bounds))

    def assert_partial(self, result):
        self.assertEqual(result['delivery'], 'partial')
        self.assertEqual(result['missing'], [APPROVER])
        self.assertEqual(len(result['items']), 1)
        self.assertIn(QUOTE, result['items'][0]['text'])

    def test_expiry_after_review_does_not_revive_a_contradicted_proof(self):
        from backend import runtime_agent
        remaining = runtime_agent.remaining
        reviewed = False
        question = '星桥暂停试用的原因是什么'

        def verdict():
            nonlocal reviewed
            reviewed = True
            return dict(verdicts=[dict(index=0,verdict='contradicted')],
                        coverage=[dict(part=question,indices=[])])

        def expire(server):
            if reviewed:
                raise TimeoutError()
            return remaining(server)

        with patch.object(runtime_agent,'remaining',side_effect=expire):
            result = self.ask(dict(items=[PROOF]),verdict,q=question+'？')
        self.assertTrue(reviewed)
        self.assertEqual(result['rejections']['contradicted'],1)
        self.assertEqual(result['items'],[])
        self.assertNotEqual(result['delivery'],'answered')

    def test_explicit_status_and_scalars_resist_a_positive_review(self):
        q = '东泵是否通过验收'
        m = '前环厚度是多少'
        pairs = [
            (q,'东泵验收未通过。','东泵已通过验收。',False),
            (q,'东泵验收未通过。','已通过验收。',False),
            (q,'东泵未通过验收。','东泵验收通过。',False),
            (q,'东泵未通过验收。','东泵验收未通过。',True),
            (q,'东泵验收未通过，随后东泵已通过验收。','东泵已通过验收。',True),
            (q,'东泵仍待验收，西泵已验收通过。','东泵已通过验收。',False),
            (q,'东泵无法确认已通过验收。','东泵已通过验收。',False),
            (q,'东泵无法确认已通过验收。','东泵无法确认已通过验收。',True),
            ('东泵有无漏液','东泵今日投入使用，未发生漏液。','东泵已发生漏液。',False),
            ('东泵有无漏液','东泵今日投入使用，未发生漏液。','东泵未发生漏液。',True),
            ('东泵有无漏液','东泵发生漏液，西泵未发生漏液。','东泵已发生漏液。',True),
            (m,'前环厚度为0.3毫米（已复测），后环厚度为0.8毫米。','0.3毫米',True),
            (m,'前环厚度为0.3毫米，后环厚度为0.8毫米。','前环厚度为0.8毫米（已确认）。',False),
            (m,'前环厚度为0.3毫米，后环厚度为0.8毫米。','前环厚度0.8毫米。',False),
            (m,'前环厚度为0.3毫米，后环厚度为0.8毫米。','0.8',False),
            (m,'前环厚度为0.3毫米，后环厚度为0.8毫米。','0.3',True),
        ]
        for rev,(part,body,answer,keep) in enumerate(pairs,1):
            with self.subTest(body=body,answer=answer):
                s.update(dict(rev=rev,rows=[dict(self.fixture.a,body=body)]))
                self.turns.clear()
                self.fixture.moves = []
                item = dict(text=answer,refs=[dict(id='a',line=1)])
                result = self.ask(dict(items=[item]),review((part,[0])),q=part+'？',ids=['a'],rev=rev+1)
                self.assertEqual(result['delivery'],'answered' if keep else 'rejected')

    def test_missing_values_and_schedules_resist_a_positive_review(self):
        date = '试机日期是哪天'
        plan = '试机最后定在哪天'
        status = '试机是否通过验收'
        cases = [
            (date,'试机时间另行通知。','十月一日。',False),
            (date,'试机时间另行通知。','下周三。',False),
            (date,'试机安排在周三。','星期三。',True),
            ('预算金额是多少','预算正在审批。','预算为三千元。',False),
            ('What is the price','Price pending.','20 yuan',False),
            ('样品有多少件','样品编号为42。','42件。',False),
            ('样品数量是多少','样品还在清点。','12',False),
            ('样品编号是多少','样品编号为42。','42',True),
            ('样品有多少件','目前共计十二件。','12件。',True),
            ('谁记录预算','财务组记录预算。','由财务组记录。',True),
            (plan,'原定周三试机。','周三。',False),
            (date,'原定周三试机。','最终定在周三。',False),
            ('最终方案是什么','原先计划分组试机。','最终方案是分组试机。',False),
            (plan,'原定周三试机。','原计划是周三。',True),
            (plan,'原定周三试机。','最终日期未确认。',True),
            (plan,'原定周三，后来确定周四试机。','周四。',True),
            (status,'试机验收安排在周三。','试机已通过验收。',False),
            (status,'周三进行试机验收。','试机验收已经通过。',False),
            (status,'试机验收安排在周三。','试机验收结果未知。',True),
            (status,'试机验收安排在周三，随后试机验收通过。','试机已通过验收。',True),
        ]
        for rev,(part,body,answer,keep) in enumerate(cases,1):
            with self.subTest(body=body,answer=answer):
                s.update(dict(rev=rev,rows=[dict(self.fixture.a,body=body)]))
                self.turns.clear()
                self.fixture.moves = []
                item = dict(text=answer,refs=[dict(id='a',line=1)])
                result = self.ask(dict(items=[item]),review((part,[0])),q=part+'？',ids=['a'],rev=rev+1)
                self.assertEqual(result['delivery'],'answered' if keep else 'rejected')

    def test_one_claim_must_support_every_mapped_measurement(self):
        body = '前环宽度为2毫米，后环宽度为7毫米。'
        s.update(dict(rev=1,rows=[dict(self.fixture.a,body=body)]))
        first, second = '前环宽度是多少','后环宽度是多少'
        both = review((first,[0]),(second,[0]))
        for value, keep in [('前环宽度为7毫米。',False),('前环宽度为2毫米。',False),
                            ('7毫米',False),(body,True)]:
            with self.subTest(answer=value):
                self.turns.clear()
                self.fixture.moves = []
                item = dict(text=value,refs=[dict(id='a',line=1)])
                result = self.ask(dict(items=[item]),both,q=first+'？'+second+'？',ids=['a'],rev=2)
                self.assertEqual(bool(result['items']),keep)
                self.assertEqual(result['delivery'],'answered' if keep else 'rejected')

    def test_decision_proof_answers_decision_question(self):
        result = self.ask(dict(items=[PROOF]), review((DECISION, [0])), q=DECISION+'？')
        self.assertEqual(result['delivery'], 'answered')
        self.assertEqual(result.get('coverage'), 'reported')
        self.assertIn('proof', result['items'][0])
        self.assertEqual(len(self.turns), 1)

    def test_proof_does_not_answer_why(self):
        why = '星桥暂停试用的原因是什么'
        result = self.ask(dict(items=[PROOF]), review((why, [])), q=why+'？', ids=['a'])
        self.assertEqual(result['items'], [])
        self.assertNotEqual(result['delivery'], 'answered')
        self.assertEqual(len(self.turns), 1)

    def test_selected_proof_does_not_answer_who_or_widen_selection(self):
        result = self.ask(dict(items=[PROOF]), GAP, ids=['a'])
        self.assert_partial(result)
        self.assertEqual(len(self.turns), 1)
        self.assertEqual({r['id'] for r in result['records']}, {'a'})

    def test_legacy_review_without_coverage_cannot_certify_a_complete_answer(self):
        result = self.ask(dict(items=[PROOF]), self.fixture.supported, ids=['a'])
        self.assertNotEqual(result['delivery'], 'answered')
        self.assertEqual(len(self.turns), 1)

    def test_feedback_expands_truncated_original_and_reviews_both_claims(self):
        result = self.ask(dict(items=[PROOF]), GAP, dict(items=[PROOF, PERSON]), COMPLETE)
        self.assertEqual(len(self.turns), 2)
        (first, reader), (repair, same_reader) = self.turns
        self.assertIs(reader, same_reader)
        self.assertEqual(repair['question'], first['question'])
        self.assertEqual(repair['missing'], [APPROVER])
        self.assertEqual([row['remaining'] for row in result['audit']], [5, 4])
        self.assertNotIn(SIGNOFF, str(json.loads(self.fixture.chat.call_args_list[0].args[1])))
        self.assertEqual(self.fixture.chat.call_count, 4)
        final = json.loads(self.fixture.chat.call_args.args[1])
        self.assertEqual({row['id'] for row in final['records']}, {'a', 'c'})
        self.assertEqual(result['delivery'], 'answered')
        self.assertEqual(result['coverage'], 'reported')
        self.assertEqual(result['missing'], [])
        self.assertEqual(len(result['items']), 2)
        self.assertIn(PERSON, result['items'])

    def test_free_text_uses_the_same_feedback_loop(self):
        item = dict(text=QUOTE, refs=PROOF['refs'])
        result = self.ask(dict(items=[item]), GAP, dict(items=[item, PERSON]), COMPLETE)
        self.assertEqual(len(self.turns), 2)
        self.assertEqual(result['delivery'], 'answered')
        self.assertEqual(result['items'], [item, PERSON])
        self.assertEqual(result['missing'], [])

    def test_reopening_short_record_cannot_promote_unchanged_answer(self):
        self.repair = [('open_record', dict(id='a'))]
        changed_vote = review((DECISION, [0]), (APPROVER, [0]))
        result = self.ask(dict(items=[PROOF]), GAP, dict(items=[PROOF]), changed_vote)
        self.assert_partial(result)
        self.assertEqual(len(self.turns), 2)

    def test_second_gap_stops_at_one_repair(self):
        result = self.ask(dict(items=[PROOF]), GAP, dict(items=[PROOF]), GAP)
        self.assert_partial(result)
        self.assertEqual(len(self.turns), 2)

    def test_new_claim_cannot_launder_an_unrelated_coverage_mapping(self):
        # The new evidence is real, but 'who' is still bound only to the old decision.
        wrong = review((DECISION, [0, 1]), (APPROVER, [0]), count=2)
        result = self.ask(dict(items=[PROOF]), GAP, dict(items=[PROOF, PERSON]), wrong)
        self.assert_partial(result)
        self.assertEqual(self.fixture.chat.call_count, 4)

    def test_equivalent_punctuation_does_not_bypass_fresh_evidence(self):
        wrong = review((DECISION, [0, 1]), (APPROVER, [0]), count=2)
        result = self.ask(dict(items=[PROOF]), GAP, dict(items=[PROOF, PERSON]), wrong,
                          q=QUESTION.rstrip('？') + '.')
        self.assertEqual(result['delivery'], 'partial')
        self.assertEqual(result['missing'], [APPROVER + '.'])
        self.assertEqual(self.fixture.chat.call_count, 4)

    def test_repair_cannot_exchange_one_missing_part_for_another(self):
        dropped = review((DECISION, []), (APPROVER, [0]))
        result = self.ask(dict(items=[PROOF]), GAP, dict(items=[PERSON]), dropped)
        self.assert_partial(result)
        self.assertEqual(self.fixture.chat.call_count, 4)

    def test_review_timeout_does_not_erase_first_result_or_promote_unreviewed_text(self):
        result = self.ask(dict(items=[PROOF]), GAP, dict(items=[PROOF, PERSON]), TimeoutError())
        self.assert_partial(result)
        self.assertEqual(len(self.turns), 2)
        self.assertEqual(self.fixture.chat.call_count, 4)

    def test_malformed_second_review_does_not_replace_verified_partial(self):
        malformed = review((DECISION, [0]), (APPROVER, [99]), count=2)
        result = self.ask(dict(items=[PROOF]), GAP, dict(items=[PROOF, PERSON]), malformed)
        self.assert_partial(result)
        self.assertEqual(len(self.turns), 2)
        self.assertEqual(self.fixture.chat.call_count, 4)

    def test_save_during_second_review_invalidates_both_answers(self):
        def change_snapshot():
            s.update(dict(rev=1, rows=[self.fixture.a]))
            return COMPLETE

        result = self.ask(dict(items=[PROOF]), GAP, dict(items=[PROOF, PERSON]), change_snapshot)
        self.assertEqual(self.fixture.chat.call_count, 4)
        with s.db() as conn:
            self.assertEqual(s.state(conn)['rev'], 2)
        self.assertIsNone(result)

    def test_repair_cannot_open_out_of_project_note(self):
        self.repair = [('open_record', dict(id='b'))]
        result = self.ask(dict(items=[PROOF]), GAP)
        self.assert_partial(result)
        self.assertEqual(len(self.turns), 2)
        self.assertEqual(result['audit'][-1]['denied'], 'unseen')
        self.assertNotIn('他项批准人赵工', s.dump(result))
        self.assertNotIn('b', {row['id'] for row in result['records']})

    def test_no_repair_when_reader_budget_is_spent(self):
        with patch.object(work_memory, 'ANSWER_READ_LIMIT', 1):
            result = self.ask(dict(items=[PROOF]), GAP)
        self.assert_partial(result)
        self.assertEqual(result['audit'][-1]['remaining'], 0)
        self.assertEqual(len(self.turns), 1)

    def test_repair_can_use_independent_original_visible_on_first_read(self):
        # The new evidence was delivered with the first lookup, but not
        # cited in its draft. No need to fetch a deliberately clipped copy.
        first = dict(self.fixture.a,body=QUOTE)
        second = dict(first,id='c',body=SIGNOFF)
        s.dispatch('/save',dict(rev=1,rows=[first,second]),http=True)
        self.repair = [('check_evidence',dict(id='c'))]
        decision = dict(text=QUOTE,refs=PROOF['refs'])
        result = self.ask(dict(items=[decision]),GAP,dict(items=[decision,PERSON]),COMPLETE,rev=2)
        self.assertEqual(len(self.turns),2)
        self.assertIn('c',{r['id'] for r in self.turns[1][0]['records']})
        self.assertEqual(result['delivery'],'answered')
        self.assertEqual(result['items'],[decision,PERSON])
        self.assertEqual(self.fixture.chat.call_count,4)

    def test_seen_original_does_not_get_a_second_vote_after_rejection(self):
        first = dict(self.fixture.a,body=QUOTE)
        second = dict(first,id='c',body=SIGNOFF)
        s.dispatch('/save',dict(rev=1,rows=[first,second]),http=True)
        both = dict(items=[dict(text=QUOTE,refs=PROOF['refs']),PERSON])
        rejected = review((DECISION,[0]),(APPROVER,[1]),count=2)
        rejected['verdicts'][1]['verdict']='contradicted'
        result = self.ask(both,rejected,both,COMPLETE,rev=2)
        self.assert_partial(result)
        self.assertEqual(self.fixture.chat.call_count,3)

    def test_unchanged_claim_cannot_use_unused_citation_to_fill_a_gap(self):
        first = dict(self.fixture.a,body=QUOTE)
        second = dict(first,id='c',body=SIGNOFF)
        s.dispatch('/save',dict(rev=1,rows=[first,second]),http=True)
        decision = dict(text=QUOTE,refs=PROOF['refs'])
        duplicate = dict(text=QUOTE,refs=PERSON['refs'])
        result = self.ask(dict(items=[decision]),GAP,dict(items=[decision,duplicate]),COMPLETE,rev=2)
        self.assert_partial(result)

    def _review_parts(self,bodies,parts):
        rows=[dict(self.fixture.a,id=str(i),body=body,closed=[]) for i,body in enumerate(bodies)]
        draft=dict(items=[dict(text=r['body'],refs=[dict(id=r['id'],quote=r['body'])]) for r in rows],omitted=0)
        self.fixture.chat.return_value=s.dump(review(*parts,count=len(rows)))
        return s.intel.adjudicate(s,draft,rows,{},None,question='？'.join(p for p,_ in parts)+'？')

    def test_calendar_context_stays_with_its_own_question_part(self):
        for date in ('周六','上半年','五月底'):
            with self.subTest(date=date):
                r=self._review_parts(['联测安排在'+date+'。','联测由林夏主持。','运送由曲明负责。'],
                                     [('联测什么时候举行',[0,1]),('运送由谁负责',[2])])
                self.assertEqual(r['missing'],[])
                self.assertEqual(len(r['items']),3)

    def test_calendar_does_not_leak_to_sibling_question(self):
        r=self._review_parts(['联测安排在周六。','发货尚需财务签字。'],
                             [('联测何时举行',[0]),('发货何时开始',[1])])
        self.assertEqual(r['missing'],['发货何时开始'])
        self.assertEqual(len(r['items']),1)

    def test_shared_index_must_supply_each_requested_value(self):
        for text,missing in [('联测由方齐负责。',['联测何时举行']),
                             ('联测周六举行。',['联测由谁负责']),
                             ('联测周六举行，由方齐负责。',[])]:
            with self.subTest(text=text):
                r=self._review_parts([text],[('联测何时举行',[0]),('联测由谁负责',[0])])
                self.assertEqual(r['missing'],missing)
                self.assertEqual(len(r['items']),1)

    def test_mapped_date_is_not_shared_across_unrelated_events(self):
        for other,keep in [('小组校准在培训会结束后开始。',True),('小组校准在南楼进行。',False)]:
            with self.subTest(note=other):
                r=self._review_parts([other,'培训会安排在下半年。'],[('培训会和小组校准何时开始',[0,1])])
                self.assertEqual(not r['missing'],keep)
                self.assertEqual(len(r['items']),2 if keep else 1)

    def test_same_source_can_explain_a_time_and_an_assignment(self):
        for phrase in ['联测周六举行，由方齐牵头。','联测周六举行，由方齐主管。']:
            with self.subTest(text=phrase):
                r=self._review_parts([phrase],[('联测何时举行',[0]),('联测由谁负责',[0])])
                self.assertFalse(r['missing'])

    def test_amount_with_magnitude_is_preserved(self):
        r=self._review_parts(['联测预算为九万。','联测由方齐负责。'],[('联测预算是多少',[0,1])])
        self.assertFalse(r['missing'])
        self.assertEqual(len(r['items']),2)

    def test_original_already_seen_must_fill_the_missing_part_itself(self):
        for version,(part,note,keep) in enumerate([
                ('星桥复审负责人是谁','星桥复审负责人是李明。',True),
                ('星桥复审负责人是谁','星桥复审地点由后勤组负责布置。',False),
                ('星桥复审负责人是谁','星桥复审负责人不是李明。',False),
                ('星桥复审负责人是谁','其他事项负责人是李明。',False),
                ('星桥复审由谁牵头','星桥复审地点为南楼。',False),
                ('星桥复审为何推迟','星桥复审地点为南楼。',False),
                ('星桥复审需要多少人','星桥复审地点为南楼。',False),
                ('星桥复审在哪里','星桥复审由方齐负责。',False)],1):
            with self.subTest(part=part,note=note):
                first = dict(self.fixture.a,body=QUOTE)
                second = dict(first,id='c',title='星桥复审',body=note)
                s.dispatch('/save',dict(rev=version,rows=[first,second]),http=True)
                self.turns.clear()
                d = dict(text=QUOTE,refs=PROOF['refs'])
                extra = dict(text=note,refs=[dict(id='c',quote=note)])
                initial = review((DECISION,[0]),(part,[]))
                final = review((DECISION,[0]),(part,[0,1]),count=2)
                r=self.ask(dict(items=[d]),initial,dict(items=[d,extra]),final,
                           q=DECISION+'？'+part+'？',rev=version+1)
                self.assertEqual(r['delivery'],'answered' if keep else 'partial')
                self.assertEqual(len(r['items']),2 if keep else 1)

    def test_time_or_address_in_separate_index_does_not_name_an_owner(self):
        for note in ('联测将在西楼举行。','联测定在周一。'):
            r=self._review_parts(['联测周六举行。',note],
                                 [('联测何时举行',[0]),('联测由谁负责',[1])])
            self.assertEqual(r['missing'],['联测由谁负责'])
            self.assertEqual(len(r['items']),1)
        r=self._review_parts(['联测周六举行。','联测由徐敏负责。','联测地点为南楼。'],
                             [('联测何时举行',[0]),('联测负责人是谁',[1,2])])
        self.assertEqual(len(r['items']),2)

    def test_short_questions_keep_separate_obligations(self):
        for q,part in [('联测何时开始，负责人呢','负责人呢'),('联测何时何地开始','何地开始')]:
            with self.subTest(q=q):
                parts=s.intel.question_parts(q)
                self.assertEqual(len(parts),2)
                self.assertEqual(parts[-1],part)
                r=self._review_parts(['联测定于周二。'],[(p,[0]) for p in parts])
                self.assertEqual(r['missing'],[part])
        r=self._review_parts(['联测定于周二在东楼举行。'],[('联测何时',[0]),('何地开始',[0])])
        self.assertFalse(r['missing'])

    def test_relative_time_belongs_to_named_event_not_an_implied_absolute_date(self):
        note='联测在校准完成后立即启动。'
        r=self._review_parts([note],[('联测何时启动',[0])])
        self.assertEqual(len(r['items']),1)
        q='联测几号启动'
        self.assertEqual(self._review_parts([note],[(q,[0])])['missing'],[q])

    def test_seen_followup_requires_same_antecedent(self):
        self.assertFalse(s.intel._fills_seen_gap('是谁批准的','海岸暂停试用由谢工批准。',[dict(text=QUOTE)]))
        self.assertTrue(s.intel._fills_seen_gap('是谁批准的',SIGNOFF,[dict(text=QUOTE)]))

    def test_rewritten_attributes_must_be_grounded_in_actual_quote(self):
        for q,quote,claim in [
                ('到货时间是什么时候','第二批货定于7月8日送达。','新排期确定了，9月16日到货。'),
                ('工单编号是什么','复审工单 WX-241，上午提交。','上午复审另补的单号是 WX-671。'),
                ('调试何时开始','调试安排在星期一。','预计是周四启动试验。'),
                ('周转箱数量是多少','清点后共17个周转箱。','周转箱合计80个。'),
                ('联测何时举行','联测定在10:15。','早会后11:30开始联测。'),
                ('复审负责人是谁','复审由孟秋负责。','张工接手了，复审负责人是陈秋。')]:
            with self.subTest(q=q):
                self.assertTrue(s.intel.unsupported_outcome(dict(text=claim,refs=[dict(id='a',quote=quote)]),
                                                            questions=[q]))

    def test_equivalent_value_spellings_are_allowed(self):
        for q,quote,claim in [
                ('到货时间是什么时候','第二批货定于7月8日送达。','07月08号到货。'),
                ('联测何时举行','联测定在17:30。','5:30 pm 进行联测。'),
                ('调试何时开始','调试安排在星期天。','计划周日启动调试。'),
                ('周转箱数量是多少','清点后共17个周转箱。','周转箱合计十七个。'),
                ('联测何时举行','联测定在09:15。','9:15进行联测。'),
                ('复审负责人是谁','复审由孟秋负责。','复审负责人是孟秋。')]:
            with self.subTest(q=q):
                self.assertFalse(s.intel.unsupported_outcome(dict(text=claim,refs=[dict(id='a',quote=quote)]),
                                                             questions=[q]))

    def test_context_restoration_cannot_chain_through_another_restored_claim(self):
        for order in [('联测负责人参加校准。','校准地点在西楼。'),
                      ('校准地点在西楼。','联测负责人参加校准。')]:
            r=self._review_parts(['联测定于周三。',*order],[('联测和校准何时开始',[0,1,2])])
            self.assertNotIn('校准地点在西楼。',[i['text'] for i in r['items']])
            self.assertEqual(r['missing'],['联测和校准何时开始'])

    def test_compare_whole_identifier_in_a_rewritten_clause(self):
        for quote,claim in [('北线复核关联表单 NX-20-A，接收人为史工。','复核由史工接收，相关表单为 NX-20-B。'),
                            ('变更单编码是 W22-X-003，已确认。','今天确认的变更单是 W22-X-103。'),
                            ('今日记录提交至 R2-004。','另据说明，提交至 R2-44。')]:
            with self.subTest(quote=quote):
                self.assertTrue(s.intel.unsupported_outcome(dict(text=claim,refs=[dict(id='a',quote=quote)]),
                                                            questions=['使用哪个编号']))
        note='先审核 NX-20-A，复核用 NX-20-B。'
        item=dict(text='复核表单是 NX-20-B。',refs=[dict(id='a',quote=note)])
        self.assertFalse(s.intel.unsupported_outcome(item,questions=['复核用哪个编号']))

    def test_owner_can_be_named_before_the_assignment(self):
        r=self._review_parts(['联测定于周三。','许工负责联测。'],
                             [('联测何时开始',[0]),('联测由谁负责',[1])])
        self.assertFalse(r['missing'])
        self.assertEqual(len(r['items']),2)

    def test_relative_time_alone_remains_a_partial_answer(self):
        part='联测何时启动'
        result=self._review_parts(['联测在校准完成后立即启动。'],[(part,[0])])
        self.assertEqual(result['missing'],[part])
        self.assertEqual(len(result['items']),1)
        when='联测周三在校准完成后立即启动。'
        self.assertEqual(self._review_parts([when],[(part,[0])])['missing'],[])

    def test_owner_and_date_do_not_cross_subjects(self):
        for key in ('评审','演练'):
            parts=[('东区'+key+'何时举行',[0]),('西区'+key+'由谁负责',[1])]
            for schedule,owner,want in [('东区','西区',[]),('东区','东区',[parts[1][0]]),
                                        ('西区','东区',[p for p,_ in parts])]:
                with self.subTest(schedule=schedule,owner=owner):
                    r=self._review_parts([schedule+key+'定于周五。',owner+key+'由罗工负责。'],parts)
                    self.assertEqual(r['missing'],want)
                    self.assertEqual(len(r['items']),2-len(want))

    def test_same_relation_still_needs_both_objects(self):
        parts=[('东区评审谁负责',[0]),('西区评审谁负责',[0])]
        r=self._review_parts(['东区评审由罗工负责。'],parts)
        self.assertEqual(r['missing'],[parts[1][0]])
        r=self._review_parts(['东区评审由罗工负责，西区评审由杜工负责。'],parts)
        self.assertFalse(r['missing'])

    def test_unambiguous_index_swap_must_keep_both_literal_answers(self):
        reviewed=[('物流演练何时举行',[1]),('物流演练由谁负责',[0])]
        bodies=['物流演练定于周四。','物流演练由沈工负责。']
        r=self._review_parts(bodies,reviewed)
        self.assertFalse(r['missing'])
        self.assertEqual(len(r['items']),2)
        r=self._review_parts([bodies[0],'物流演练资料由沈工负责。'],reviewed)
        self.assertTrue(r['missing'])

    def test_seen_date_must_match_event_and_action(self):
        for part in ['仓储联测何时启动','仓储联测什么时候启动']:
            for quote,expected in [('仓储联测定于周三启动。',True),('仓储联测定于周三结束。',False),
                                   ('仓储联测动员会定于周三启动。',False),('仓储联测原定周三启动，后取消。',False)]:
                with self.subTest(part=part,quote=quote):
                    self.assertEqual(s.intel._fills_seen_gap(part,quote,[dict(text='仓储联测由沈工负责。')]),expected)

    def test_measured_english_statement_keeps_unit_and_scale(self):
        quote='The finished panel thickness is 12.5 mm.'
        for claim,reject in [
                ('The finished panel thickness is 12.5 cm.',True),
                ('The finished panel thickness is 12.50 mm.',False),
                ('The finished panel thickness is 12.5 mm.',False),
                ('The finished panel thickness is 125 mm.',True)]:
            with self.subTest(claim=claim):
                item=dict(text=claim,refs=[dict(id='0',quote=quote)])
                self.assertEqual(s.intel.unsupported_outcome(item,questions=['最终厚度是多少']),reject)

    def test_swapping_two_named_events_requires_unique_matches(self):
        notes=['西区演练定于周三。','东区演练定于周五。']
        parts=[('东区演练何时举行',[0]),('西区演练何时举行',[1])]
        answer=self._review_parts(notes,parts)
        self.assertFalse(answer['missing'])
        self.assertEqual(len(answer['items']),2)
        answer=self._review_parts([notes[0],'南区演练定于周五。'],parts)
        self.assertTrue(answer['missing'])

    def test_numeric_identifiers_are_exact_without_changing_date_semantics(self):
        question=['原文记的是什么']
        for source, claim, reject in [
                ('设备编号为 730-118-21。','设备编号为 730-118-2。',True),
                ('设备编号为 730-118-21。','设备编号为 730-118-221。',True),
                ('设备编号为 730-118-21。','设备编号为 730-118-021。',True),
                ('新批次 24-002-18。','新批次 24-002-18。',False),
                ('交付日期为 2026-04-09。','交付日期为 2026-4-9。',False),
                ('样机厚度为 1.20 mm。','样机厚度为 1.2 mm。',False),
                ('上次测得 21 个。','上次测得 21 个。',False)]:
            with self.subTest(claim=claim):
                item=dict(text=claim,refs=[dict(id='0',quote=source)])
                self.assertEqual(s.intel.unsupported_outcome(item,questions=question),reject)

    def test_modal_contractions_and_emphatic_denials(self):
        for quote,claim,reject in [
                ('We did not change the date.','We did change the date.',True),
                ('Reed cannot ship today.','Reed can ship today.',True),
                ("Reed can't ship today.",'Reed can ship today.',True),
                ("They couldn't ship today.",'They could ship today.',True),
                ("They wouldn't ship today.",'They would ship today.',True),
                ("We won't go tomorrow.",'We will go tomorrow.',True),
                ("They didn't sign.","They didn't sign.",False),
                ("We won't go tomorrow.",'We will not go tomorrow.',False),
                ('They did not only sign the plan.','They did sign the plan.',False)]:
            with self.subTest(quote=quote):
                item=dict(text=claim,refs=[dict(id='0',quote=quote)])
                self.assertEqual(s.intel.unsupported_outcome(item,questions=['What happened?']),reject)

    def test_changes_to_embedded_numbers_do_not_borrow_digits_from_other_fields(self):
        for quote,claim in [
                ('申请单 700-515-24 由 4 组复核。','申请单 700-515-44 由 4 组复核。'),
                ('We have 2 shelves and 18 boxes.','We have 2 shelves and 12 boxes.'),
                ('A组有2个计划，实际订购18套。','A组有2个计划，实际订购12套。')]:
            with self.subTest(quote=quote):
                item=dict(text=claim,refs=[dict(id='0',quote=quote)])
                self.assertTrue(s.intel.unsupported_outcome(item,questions=['具体记录是什么']))

    def test_repeated_numbers_are_not_interchangeable_between_roles(self):
        quote='Batch 2 passed and batch 18 failed.'
        for claim, rejected in [('Batch 2 passed and batch 12 failed.',True),
                                ('Batch 2 passed and batch 18 failed.',False)]:
            item=dict(text=claim,refs=[dict(id='0',quote=quote)])
            self.assertEqual(s.intel.unsupported_outcome(item,questions=['Which batch failed?']),rejected)

    def test_reassign_only_unique_complete_literals_in_one_project(self):
        def run(questions, *, other_project=False, duplicate_ref=False):
            notes=['物流演练定于周四。','物流演练由沈工负责。']
            rows={str(i):dict(self.fixture.a,id=str(i),body=b) for i,b in enumerate(notes)}
            if other_project:
                rows['1']['p']='另一项目'
            items=[dict(text=b,refs=[dict(id=str(i),quote=b)]) for i,b in enumerate(notes)]
            if duplicate_ref:
                items[0]['refs'].append(dict(id='1',quote=notes[1]))
            parts=[dict(part=q,indices=[1-i]) for i,q in enumerate(questions)]
            s.intel._align_literals(parts,items,rows,set(),{0:'supported',1:'supported'})
            return [p['indices'] for p in parts]
        shared=['物流演练何时举行','谁负责']
        self.assertEqual(run(shared),[[0],[1]])
        self.assertEqual(run(shared,other_project=True),[[1],[0]])
        self.assertEqual(run(shared,duplicate_ref=True),[[1],[0]])
        self.assertEqual(run(['什么时候','谁负责']),[[1],[0]])



    def test_premise_content_and_retraction_cannot_be_swapped(self):
        decision='决定将货物送往福城'
        raw='若商检通过，'+decision
        def kept(body,claim,excerpt):
            row=dict(self.fixture.a,body=body,title='')
            draft=dict(items=[dict(text=claim,refs=[dict(id=row['id'],quote=excerpt)])])
            self.fixture.chat.return_value=s.dump(dict(verdicts=[dict(index=0,verdict='supported')]))
            return s.intel.review(s,s.dump(draft),[row])['items']
        self.assertFalse(kept(raw,raw.replace('商检','复核'),raw))
        for source in ['以联调通过为前提，'+decision, '待测试完成后，'+decision,
                       decision+'。该安排须经主任签字方可生效。',decision+'。This decision was revoked.']:
            with self.subTest(source=source):
                self.assertFalse(kept(source,decision,decision))
        self.assertTrue(kept('若超时，记录异常，另'+decision,decision,decision))
        self.assertTrue(kept(decision+'。运输通道被取消。',decision,decision))


    def test_a_time_qualifier_does_not_change_the_assignment_subject(self):
        for raw in ['北楼定于周四，已明确由何平负责在当天整理回执。',
                    '确定由卫临负责在5月4日整理回执。','周四安排何平负责整理回执。']:
            result=self._review_parts([raw],[('谁负责整理回执',[0])])
            self.assertFalse(result['missing'])
        self.assertTrue(self._review_parts(['复核由何平负责。'],[('谁负责整理回执',[0])])['missing'])


    def test_only_unambiguous_whole_evidence_can_restore_wiki_context(self):
        from backend import qualifications
        literal='决定交付。'
        body='若复验通过，'+literal
        def reviewed(row,claim=literal):
            raw=dict(items=[dict(text=claim,refs=[dict(id='x',quote=literal)])],omitted=0)
            qualifications.restore_literal(raw,{'x':row})
            return raw['items'][0]['text']
        source=dict(title='',body=body)
        for row in [dict(source,truncated=True),dict(source,title=literal),
                    dict(source,body=body+'[excluded]'),dict(source,body='附录'*230+body),
                    dict(source,body=body+'甲。乙。')]:
            self.assertEqual(reviewed(row),literal)
        self.assertEqual(reviewed(source,'尚未确认交付。'),'尚未确认交付。')
        self.assertEqual(reviewed(source),body)

    def test_repeated_or_hidden_text_cannot_transfer_qualifications(self):
        from backend import qualifications
        record='审阅完毕。若复核通过，审阅完毕。若签字，结束。'
        spans,_=qualifications.constraints(record)
        self.assertTrue(qualifications.touches(record,'审阅完毕',spans))
        self.assertFalse(qualifications.touches(record,'不存在',spans))
        self.assertFalse(qualifications.touches(record,'',spans))
        self.assertFalse(qualifications.conditional('评估等级的截止日期改成后天'))
        self.assertTrue(qualifications.conditional('等项目上线后，提交报告'))
        self.assertIsNone(shapes.owner_statement('验收由谁负责','验收负责人是待定。'))
        first='完成测试。'
        second='复测已完成。'
        record=first+'[excluded]上述决定已撤回。'+'若批准，'+second+'备注'*300
        knowledge=dict(summary='截短',taskUpdates=[dict(quote=q) for q in (first,second)])
        qualifications.filter_extraction(record,knowledge)
        self.assertEqual(knowledge,dict(summary='完成测试',taskUpdates=[dict(quote=first)]))

    def test_independent_original_survives_unrelated_conditions(self):
        for note,part in [
            ('若延误，联系园区。已确定由叶工负责搬迁。','谁负责搬迁'),
            ('若未到货，开票改期。确认交接定于周五。','交接是什么时间'),
            ('若取消派车，等待通知。搬迁由安工负责。','搬迁目前由谁负责'),
            ('Installation is on Tuesday. If late, notify us.','When is installation'),
            ('如未批准，周会取消。另，资料由黄工负责。','资料由谁负责')]:
            with self.subTest(part=part):
                self.assertFalse(self._review_parts([note],[(part,[0])])['missing'])
        for raw in ['若批准，搬迁由安工负责。会签由尤工负责。',
                    '若批准，交接定于周四。开箱定于周六。']:
            part='搬迁由谁负责' if '搬迁' in raw else '交接何时举行'
            self.assertEqual(self._review_parts([raw],[(part,[0])])['missing'],[part])

    def test_unconditional_excerpt_of_a_mixed_quote_is_supported(self):
        body='若无回执，计划延期。定稿已提交。'
        record=dict(self.fixture.a,body=body)
        claim='定稿已提交。'
        item=dict(text=claim,refs=[dict(id=record['id'],quote=body)])
        self.fixture.chat.return_value=s.dump(dict(verdicts=[dict(index=0,verdict='supported')]))
        self.assertTrue(s.intel.review(s,s.dump(dict(items=[item])),[record])['items'])
        item['text']='计划延期。'
        self.assertFalse(s.intel.review(s,s.dump(dict(items=[item])),[record])['items'])

    def test_one_explicit_subject_cannot_take_another_subjects_value(self):
        for part,wrong in [('交接何时举行','签约定于周五。'),('例会由谁负责','评审由乔松负责。')]:
            self.assertEqual(self._review_parts([wrong],[(part,[0])])['missing'],[part])

    def test_conditions_are_not_resolved_by_a_second_clause(self):
        owner='验货由叶工负责。'
        date='开箱定于周五。'
        parts=[('验货由谁负责',[0]),('开箱何时举行',[1])]
        for raw in ('若法务批准，'+owner, '验货由叶工负责，前提是法务签字。',
                    '如果审批通过，项目才启动，'+owner,'若法务批准，验货由叶工负责，开箱由赵工负责。'):
            with self.subTest(raw=raw):
                result=self._review_parts([raw,date],parts)
                self.assertEqual(result['missing'],[parts[0][0]])
                self.assertEqual([i['text'] for i in result['items']],[date])
        for raw in ('若停运，取消发货。'+owner, owner+'如果过期，记录异常。', '如果停运，取消发货；'+owner):
            self.assertFalse(self._review_parts([raw,date],parts)['missing'],raw)

    def test_original_qualifier_survives_excerpts_and_wiki_review(self):
        def check(record,quote,claim):
            row=dict(self.fixture.a,body=record,title='')
            raw=s.dump(dict(items=[dict(text=claim,refs=[dict(id=row['id'],quote=quote)])]))
            self.fixture.chat.return_value=s.dump(dict(verdicts=[dict(index=0,verdict='supported')]))
            return s.intel.review(s,raw,[row])['items']

        for source,excerpt in [('如果复核通过，确定切换数据源。','确定切换数据源'),
                               ('确定切换数据源，前提是复核通过。','确定切换数据源'),
                               ('If approved, Kim owns delivery.','Kim owns delivery'),
                               ('Kim owns delivery only if approved.','Kim owns delivery')]:
            with self.subTest(source=source):
                self.assertFalse(check(source,excerpt,excerpt))
                self.assertFalse(check(source,source,excerpt))
                self.assertTrue(check(source,source,source))
                self.assertTrue(check(source+'墨竹已经上线。','墨竹已经上线','墨竹已经上线'))
        self.assertFalse(check('若获批，林工负责上线。','林工负责上线','林工负责上线'))
        self.assertTrue(check('林工负责上线。','林工负责上线','林工负责上线'))

    def test_pending_dates_do_not_complete_the_current_question(self):
        for raw in ['若放行，交接定于周五。','交接原定周五，后来取消。','交接周五启动不了。','交接定于周五，已撤销。']:
            with self.subTest(raw=raw):
                r=self._review_parts([raw],[('交接何时启动',[0])])
                self.assertEqual(r['missing'],['交接何时启动'])
        self.assertFalse(self._review_parts(['若放行，交接定于周五。'],[('若放行，交接何时启动',[0])])['missing'])
        self.assertFalse(self._review_parts(['若放行，交接定于周五。后来确认交接周三启动。'],
                                            [('交接何时启动',[0])])['missing'])

    def test_one_explicit_answer_survives_a_bad_review_permutation(self):
        for first,second,other in [
                ('采购会何时举行','复核会由谁负责','归档会由白工负责。'),
                ('采购会何时举行','复核会何时举行','归档会定于周四。'),
                ('采购会何时举行','采购会由谁负责','采购会地点为二楼。')]:
            notes=['采购会定于周三。',other]
            for order in (0,1):
                with self.subTest(second=second,order=order):
                    answer=self._review_parts(notes[::1-2*order],[(first,[1-order]),(second,[order])])
                    self.assertEqual(answer['missing'],[second])
                    self.assertEqual([r['text'] for r in answer['items']],notes[:1])

    def test_preserve_a_valid_original_when_the_crossed_alternative_is_partial(self):
        date='采购会定于周三在南楼举行。'
        parts=[('采购会何时举行',[0]),('复核会何时举行',[1])]
        answer=self._review_parts([date,'采购会定于周三。'],parts)
        self.assertEqual(answer['missing'],['复核会何时举行'])
        self.assertEqual([r['text'] for r in answer['items']],[date])

    def test_a_stack_of_copies_does_not_hide_a_revision_in_the_same_snapshot(self):
        original='坞桥验收负责人是金柏。'
        rows=[dict(self.fixture.a,id=f's{i}',title='',body=original) for i in range(12)]
        old=s.dispatch('/save',dict(rev=1,rows=rows),http=True)['rev']
        with s.db() as db:
            known=db.execute('SELECT MAX(ts) FROM journal').fetchone()[0]
        rows+=[dict(rows[0],id='correction',day='2025-04-02',body='更正，坞桥验收负责人改为孟青。'),
               dict(rows[0],id='handoff',day='2025-04-03',body='今天起坞桥验收改由齐枫负责。'),
               dict(rows[0],id='other',p='柳州',body='坞桥验收负责人改为石静。')]
        rev=s.dispatch('/save',dict(rev=old,rows=rows),http=True)['rev']
        def first(**limits):
            scope=work_memory.Scope.parse(dict(project=self.fixture.a['p'],**limits))
            session=work_memory.EvidenceSession(s,scope,rev)
            hits,_=session.search('坞桥验收负责人是谁？',False,6)
            return {row['id'] for row in hits}
        for bounds in ({'validOn':'2025-04-03'},{}):
            hits=first(**bounds)
            self.assertTrue({'correction','handoff'}<=hits)
            self.assertNotIn('other',hits)
        self.assertTrue(first(knownAt=known).isdisjoint({'correction','handoff'}))
        self.assertNotIn('handoff',first(validOn='2025-04-02'))


class PartBinding(unittest.TestCase):
    def test_same_role_different_events(self):
        notes = ['仓库复核由高工负责。', '仓库复核资料由林工负责。', '合同复核由许工负责。']
        for part in ('仓库复核谁负责', '谁负责仓库复核', '仓库复核的负责人是谁'):
            self.assertEqual(shapes.request_subject(part), '仓库复核')
            self.assertEqual([shapes.binding(part, n) for n in notes], [True, False, False])
        self.assertIs(shapes.binding('仓库复核由谁负责', '高工负责仓库复核。'), True)
        self.assertIs(shapes.binding('仓库复核何时举行', '合同复核定在周三。'), False)

    def test_clauses_cannot_lend_values_to_one_another(self):
        joint = '货架核验定于周三。门禁核验由叶工负责。'
        for part, expected in [('货架核验何时举行', True), ('门禁核验谁负责', True),
                               ('货架核验谁负责', False), ('门禁核验何时举行', False)]:
            self.assertIs(shapes.binding(part, joint), expected)
        two = '货架核验定于周三，门禁核验定于周五。'
        for subject in ('货架核验', '门禁核验'):
            self.assertIs(shapes.binding(subject + '何时举行', two), True)

    def test_unsupported_or_qualified_text_is_not_a_positive_binding(self):
        self.assertIsNone(shapes.binding('预算有多少', '预算为16万元。'))
        self.assertIsNone(shapes.binding('何时开始', '验货定于周三。'))
        self.assertIsNone(shapes.binding('验货何时开始', '验货时间未确认。'))
        self.assertIsNone(shapes.binding('验货和联测何时开始', '验货定于周三。'))

    def test_extra_context_and_reordered_actions_are_not_mismatches(self):
        for question, quote in [
                ('联测何时', '联测定于周二在东楼举行。'),
                ('联测何时举行', '联测定于周二在东楼举行。'),
                ('联测何时举行', '联测周五进行。'),
                ('北岛演示何时进行', '北岛演示将在周三进行。'),
                ('冬季班什么时候开课', '冬季班开课日期是十月一日。'),
                ('装车排期最终定在哪天', '装车排期最终改到五月二十日。'),
                ('礼堂是哪天启用的', '礼堂于周一启用。'),
                ('试制实际上哪天通过验收', '试制五月二日验收通过。')]:
            with self.subTest(question=question):
                self.assertIsNot(shapes.binding(question, quote), False)
        self.assertIs(shapes.binding('联测何时启动', '联测周五结束。'), False)

    def test_date_completion_requires_one_matching_affirmative_event(self):
        question = '机柜验收何时启动'
        for note in ['机柜验收定于周四启动。', '机柜验收时间是星期六。',
                     '机柜验收下周五启动。', '机柜验收定于3月11日启动。',
                     '机柜验收于2026年4月12日启动。', '机柜验收周一下午启动。']:
            self.assertTrue(shapes.date_completion(question, note), note)
        for note in ['机柜验收周四结束。', '机柜验收地点在9号楼。', '机柜验收时间未定。',
                     '机柜验收若获批则周四启动。', '机柜验收周五启动不了。', '机柜验收会在周三启动吗？',
                     '机柜验收原定周五启动，已取消。', '机柜验收定于周五启动后取消。',
                     '机柜验收的准备会定于周三启动。', '夹具验收定于周三启动。', '机柜验收周五或周六启动。']:
            self.assertFalse(shapes.date_completion(question, note), note)
        self.assertFalse(shapes.date_completion('何时启动', '机柜验收周四启动。'))
        self.assertFalse(shapes.date_completion('机柜验收谁负责', '机柜验收周四启动。'))

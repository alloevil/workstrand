"""Controlled Hermes responses against real SQLite, scope and tool callbacks."""
import json
import unittest
from unittest.mock import patch

import server as s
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

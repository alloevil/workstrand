"""Offline controls for free-form answers, including an overconfident reviewer."""
import json
from types import SimpleNamespace
from unittest import TestCase

from backend import intelligence


class EvidenceControls(TestCase):
    def check_review(self, text, sources, *, keep):
        """Each source is either the entire cited body or (visible body, exact quote)."""
        records, refs = [], []
        for i, source in enumerate(sources):
            body, quote = (source, source) if isinstance(source, str) else source
            records.append(dict(id=str(i), title='', body=body))
            refs.append(dict(id=str(i), quote=quote))
        item = dict(text=text, refs=refs)
        raw = json.dumps(dict(items=[item]), ensure_ascii=False)
        reviewer = SimpleNamespace(chat=lambda *_: '{"verdicts":[{"index":0,"verdict":"supported"}]}')
        rejected = {}
        result = intelligence.review(reviewer, raw, records, rejections=rejected)
        self.assertEqual(result['items'], [item] if keep else [])
        self.assertEqual(result['omitted'], 0 if keep else 1)
        # A rejected interpretation still has a valid literal quotation.
        self.assertEqual(rejected, {} if keep else {'insufficient': 1})

    def test_polarity_and_uncertainty(self):
        for body, text in [
            ('机房未发生停电', '机房已停电'),
            ('机房已发生停电', '机房未停电'),
            ('用户未进行投诉', '用户投诉'),
            ('用户可能投诉', '用户已投诉'),
            ('交期不确定', '交期已确认'),
            ('交期可能已确认', '交期已确认'),
            ('供应商尚未确认交期', '供应商已确认交期'),
            ('供应商未确认交期', '供应商已确认交期'),
        ]:
            with self.subTest(body=body, text=text):
                self.check_review(text, [body], keep=False)
            with self.subTest(body=body, text=body):
                self.check_review(body, [body], keep=True)

    def test_explicit_reversal(self):
        for positive, negative, fragment in [
            ('星桥已批准延期。', '星桥并未批准延期。', '批准延期'),
            ('青松泵已经启用。', '青松泵尚未启用。', '启用'),
            ('南塔完成巡检。', '南塔没有完成巡检。', '完成巡检'),
            ('东区已收到图纸。', '东区并没有收到图纸。', '收到图纸'),
            ('北区已签字。', '北区暂未签字。', '签字'),
            ('The team approved the layout.', 'The team has not approved the layout.', 'approved the layout'),
            ('The order was released.', 'The order was not released.', 'released'),
            ('North signed the lease.', 'North did not sign the lease.', 'sign the lease'),
            ('The team approved the layout.', 'The team didn’t approve the layout.', 'approve the layout'),
            ('Rig 21 has shipped.', 'Rig 21 has never shipped.', 'shipped'),
        ]:
            with self.subTest(negative=negative):
                self.check_review(positive, [negative], keep=False)
                self.check_review(positive, [(negative, fragment)], keep=False)
                self.check_review(negative, [positive], keep=False)
                self.check_review(negative, [negative], keep=True)
                self.check_review(positive, [positive], keep=True)

    def test_contradiction_stays_local_to_the_assertion(self):
        for negative, other, positive in [
            ('东区未提交清单。', '西区已提交清单。', '东区已提交清单。'),
            ('Unit A was not sealed.', 'Unit B was sealed.', 'Unit A was sealed.'),
        ]:
            with self.subTest(negative=negative):
                self.check_review(positive, [negative, other], keep=False)
                self.check_review(positive, [other + ' ' + negative], keep=False)
                self.check_review(other, [negative, other], keep=True)
                # The order of references does not establish chronology.
                for sources in ([negative, positive], [positive, negative], [negative + ' ' + positive]):
                    self.check_review(positive, sources, keep=False)
                    self.check_review(negative, sources, keep=False)
                self.check_review(positive, [(negative + ' ' + positive, negative)], keep=False)
                self.check_review(negative + ' ' + positive, [negative, positive], keep=True)

    def test_qualifiers_are_not_single_negations(self):
        for original, wrong in [
            ('东区并非没有提交清单。', '东区没有提交清单。'),
            ('北塔并不是未启用。', '北塔未启用。'),
            ('星桥已批准延期的说法已撤回。', '星桥已批准延期'),
        ]:
            with self.subTest(original=original):
                self.check_review(wrong, [(original, wrong if wrong in original else original)], keep=False)
                self.check_review(original, [original], keep=True)
        self.check_review('北塔已启用。', ['北塔尚未验收，但北塔已启用。'], keep=True)
        self.check_review('The rig was sealed.', ['The rig was not ready. The rig was sealed.'], keep=True)

    def test_explicit_transition_applies_to_the_same_assertion(self):
        for body, current, stale in [
            ('甲未签字，次日甲已签字。', '甲已签字', '甲未签字'),
            ('甲已签字，随后甲未签字。', '甲未签字', '甲已签字'),
            ('乙未签字，随后甲已签字。', '甲已签字', '乙已签字'),
            ('Unit A was sealed. Later Unit A was not sealed.', 'Unit A was not sealed.', 'Unit A was sealed.'),
            ('Unit A was not sealed. Later Unit A was sealed.', 'Unit A was sealed.', 'Unit A was not sealed.'),
        ]:
            with self.subTest(body=body):
                self.check_review(stale, [body], keep=False)
                self.check_review(current, [body], keep=True)
                self.check_review(body, [body], keep=True)
        self.check_review('甲已批准延期', ['甲已批准延期，随后撤回。'], keep=False)
        self.check_review('甲已批准延期', ['甲已批准延期，随后撤回其他决定。'], keep=True)

    def test_matching_assertion_with_explicit_markers(self):
        for denial, fragment, affirmative in [
            ('Unit 42 did not submit the logs.', 'submit the logs', 'Unit 42 submitted the logs.'),
            ('Unit 42 never signed the log.', 'signed', 'Unit 42 signed the log.'),
            ('The crew did not plan the trip.', 'plan the trip', 'The crew planned the trip.'),
            ('The crew did not write the log.', 'write the log', 'The crew wrote the log.'),
            ('The team failed to approve the plan.', 'approve the plan', 'The team approved the plan.'),
            ('Sam is no longer responsible for lift K.', 'responsible for lift K', 'Sam is responsible for lift K.'),
            ('No defects were found.', 'defects', 'Defects were found.'),
            ('雁川不再由桑工负责北线', '由桑工负责北线', '雁川由桑工负责北线'),
            ('北仓未能完成校验', '完成校验', '北仓完成校验'),
            ('松亭无缺陷', '缺陷', '松亭有缺陷'),
            ('北站不由陆工负责', '陆工负责', '陆工负责北站'),
            ('测试失败', '测试', '测试成功'),
            ('Deployment failed.', 'Deployment', 'Deployment succeeded.'),
        ]:
            with self.subTest(denial=denial):
                self.check_review(affirmative, [denial], keep=False)
                self.check_review(affirmative, [(denial, fragment)], keep=False)
                self.check_review(denial, [affirmative], keep=False)
                self.check_review(denial, [denial], keep=True)
                self.check_review(affirmative, [affirmative], keep=True)

    def test_short_citation_cannot_cherry_pick_the_first_match(self):
        for body, quote, wrong, right in [
            ('西站已提交清单。东站并未提交清单。', '提交清单', '东站提交清单', '西站提交清单'),
            ('Unit 2 was sealed. Unit 3 was not sealed.', 'sealed', 'Unit 3 was sealed.', 'Unit 2 was sealed.'),
        ]:
            with self.subTest(body=body):
                self.check_review(wrong, [(body, quote)], keep=False)
                self.check_review(right, [(body, quote)], keep=True)
        self.check_review('北站已签字', [('北站未[excluded]北站已签字', '签字')], keep=True)
        self.check_review('北站已签字', [('北站已签字[excluded]北站未签字', '签字')], keep=False)

    def test_retracted_or_unverified_assertions(self):
        for body, claim in [
            ('甲已批准延期，随后被撤回。', '甲已批准延期'),
            ('验收通过，随后被撤销并改为未通过。', '验收通过'),
            ('尚未确认验收通过。', '验收通过'),
        ]:
            with self.subTest(body=body):
                self.check_review(claim, [body], keep=False)
                self.check_review(claim, [(body, claim)], keep=False)
                self.check_review(body, [body], keep=True)
        self.check_review('验收未通过', ['验收通过，随后被撤销并改为未通过。'], keep=True)
        self.check_review('验收通过', ['尚未确认验收通过，随后验收通过。'], keep=True)

    def test_non_denials_and_different_subjects(self):
        for body, claim in [
            ('The team not only passed the test but set a record.', 'The team passed the test.'),
            ('This issue is not uncommon.', 'This issue is common.'),
            ('The deadline is no later than Friday.', 'Friday is the latest deadline.'),
            ('北站不由陆工负责，南站由陆工负责。', '陆工负责南站'),
            ('预检失败。测试成功。', '测试成功'),
            ('Deployment failed. Inspection succeeded.', 'Inspection succeeded.'),
        ]:
            with self.subTest(body=body):
                self.check_review(claim, [body], keep=True)

    def test_quoted_separator_does_not_hide_a_retraction(self):
        claim = '甲已批准延期'
        for separator in ('，', '。', ' ，  ', '。  ', '; ', '. '):
            for quote in dict.fromkeys((claim, claim + separator.rstrip(), claim + separator)):
                body = claim + separator + '随后被撤回了。'
                with self.subTest(body=body, quote=quote):
                    self.check_review(claim, [(body, quote)], keep=False)
                    self.check_review(body, [body], keep=True)
        self.check_review(claim, [(claim + '，随后撤回。', claim + '，')], keep=False)
        self.check_review(claim, [(claim + '，[excluded]随后撤回。', claim + '，')], keep=True)
        body = '验收通过，随后被撤销并改为未通过。'
        for text in ('验收通过', '验收未通过'):
            self.check_review(text, [(body, '验收通过，')], keep=False)

    def test_short_quote_of_an_explicit_replacement(self):
        body = '甲签字，随后撤回并改为甲未签字。'
        old, current = '甲已签字。', '甲未签字。'
        for quote in (body, '甲未签字', '未签字', '随后撤回并改为甲未签字'):
            with self.subTest(quote=quote):
                self.check_review(old, [(body, quote)], keep=False)
                self.check_review(current, [(body, quote)], keep=True)
        for quote in ('甲签字', '甲签字，', '甲签字，随后撤回', '甲签字，随后撤回并改为'):
            with self.subTest(quote=quote):
                self.check_review(old, [(body, quote)], keep=False)
                self.check_review(current, [(body, quote)], keep=False)

    def test_elliptical_replacement_requires_a_unique_antecedent(self):
        transition = '随后撤回并改为未签字'
        body = '甲签字，' + transition + '。'
        for quote in ('未签字', transition, body):
            with self.subTest(quote=quote):
                self.check_review('甲已签字。', [(body, quote)], keep=False)
                self.check_review('甲未签字。', [(body, quote)], keep=True)
                self.check_review('乙未签字。', [(body, quote)], keep=False)
        for prior in ('', '甲和乙签字，', '甲签字，[excluded]', '甲签字，乙盖章，',
                      '乙签字，' + transition + '。甲签字，'):
            for claim in ('甲已签字。', '甲未签字。'):
                with self.subTest(prior=prior, claim=claim):
                    self.check_review(claim, [(prior + transition, '未签字')], keep=False)

    def test_replacement_inherits_only_a_complete_single_predicate(self):
        for action in ('提交最终验收报告', '批准供应商延期申请', '完成跨区域网络切换',
                       '完成R1验收报告', '提交API接口清单', '完成P0-P1切换', '提交v2.1报告',
                       '校验A_B+C/D标识', '核对' + '甲' * 58):
            correction = '随后撤回并改为未' + action
            prior = '甲' + action + '，'
            for quote in ('未' + action, correction):
                with self.subTest(action=action, quote=quote):
                    self.check_review('甲已' + action, [(prior + correction, quote)], keep=False)
                    self.check_review('甲未' + action, [(prior + correction, quote)], keep=True)
                    self.check_review('乙未' + action, [(prior + correction, quote)], keep=False)
                    for claim in ('甲已' + action, '甲未' + action):
                        self.check_review(claim, [(correction, quote)], keep=False)
        for action in ('核对' + '甲' * 59, '签字并盖章', '提交图纸和报告', '签字或盖章', '签字、盖章',
                       '完成R1&切换', '校验A#B标志', '校验<API>接口', '提交API  接口清单'):
            body = '甲' + action + '，随后撤回并改为未' + action
            with self.subTest(action=action):
                for claim in ('甲已' + action, '甲未' + action):
                    self.check_review(claim, [(body, '未' + action)], keep=False)
        for gap in ('\n', '。', '；', '[excluded]', '临时'):
            body = '甲提交' + gap + '最终验收报告，随后撤回并改为未提交最终验收报告'
            with self.subTest(gap=gap):
                self.check_review('甲未提交最终验收报告', [(body, '未提交最终验收报告')], keep=False)

    def test_mixed_predicate_never_splices_fragments(self):
        action = '完成R1验收报告'
        for gap in ('\n', '，', ';', '[excluded]', '/R2'):
            body = '甲完成R1' + gap + '验收报告，随后撤回并改为未' + action
            with self.subTest(gap=gap):
                for claim in ('甲已' + action, '甲未' + action):
                    self.check_review(claim, [(body, '未' + action)], keep=False)

    def test_english_retraction_and_short_denied_actions(self):
        plan = 'The plan was approved.'
        for quote in (plan, plan[:-1], 'approved'):
            with self.subTest(quote=quote):
                self.check_review(plan, [(plan + ' Later it was withdrawn.', quote)], keep=False)
                self.check_review(plan, [(plan + ' Later the proposal was withdrawn.', quote)], keep=True)
                self.check_review(plan, [(plan + ' [excluded]Later it was withdrawn.', quote)], keep=True)
        denial = 'Unit 42 did not submit the logs.'
        self.check_review('Submitted the logs.', [(denial, 'submit the logs')], keep=False)
        self.check_review('The logs.', [denial], keep=True)
        self.check_review('Unit 43 submitted the logs.', [denial, 'Unit 43 submitted the logs.'], keep=True)
        self.check_review('There is a defect.', ['There is not a defect.'], keep=False)
        self.check_review('There is not a defect.', ['There is a defect.'], keep=False)

    def test_predicate_without_subject_is_not_an_affirmative_quote(self):
        for body, predicate in [('复核未完成', '完成'), ('Atlas is not approved.', 'approved')]:
            with self.subTest(body=body):
                self.check_review(predicate, [(body, predicate)], keep=False)
                self.check_review(predicate, [body], keep=False)
                self.check_review(body, [body], keep=True)
        self.check_review('入库完成', ['复核未完成，入库完成'], keep=True)
        self.check_review('Sol is approved.', ['Atlas is not approved. Sol is approved.'], keep=True)
        self.check_review('报告', ['复核未提交报告。'], keep=True)
        self.check_review('Atlas', ['Atlas is not approved.'], keep=True)
        self.check_review('完成', ['复核未完成，随后复核已完成。'], keep=True)
        for name in ('未央站', '未来城'):
            with self.subTest(name=name):
                self.check_review(name + '已启用', [name + '未启用'], keep=False)
                self.check_review(name + '启用', [name + '未启用'], keep=False)
                self.check_review(name + '未启用', [name + '启用'], keep=False)
                self.check_review(name + '已启用', [name + '已启用'], keep=True)
                self.check_review('启用', [name + '已启用'], keep=True)

    def test_unverified_and_terminal_statuses(self):
        for body, fragment, wrong in [
            ('甲尚未确认验收通过。', '验收通过', '验收通过'),
            ('甲尚未确认验收通过。', '验收通过', '甲已确认验收通过'),
            ('The sample was not confirmed as passed.', 'passed', 'The sample was confirmed as passed.'),
            ('The acceptance was not confirmed as passed.', 'passed', 'The acceptance passed.'),
            ('测试失败了。', '测试', '测试成功了'),
            ('There is no defect in bench A.', 'defect', 'There is a defect in bench A.'),
            ('There was no alarm.', 'alarm', 'There was an alarm.'),
        ]:
            with self.subTest(body=body):
                self.check_review(wrong, [body], keep=False)
                self.check_review(wrong, [(body, fragment)], keep=False)
                self.check_review(body, [body], keep=True)

    def test_negated_english_denial(self):
        wrong = 'Blue Needle did not complete calibration.'
        right = 'Blue Needle completed calibration.'
        for prefix in ('It is not true that ', "It isn't true that "):
            body = prefix + wrong
            with self.subTest(body=body):
                self.check_review(wrong, [body], keep=False)
                self.check_review(wrong, [(body, wrong)], keep=False)
                self.check_review(right, [body], keep=True)
                self.check_review(body, [body], keep=True)

    def test_partial_quotations(self):
        for body, quote, text in [
            ('未发生停电。', '停电。', '已发生停电'),
            ('验收结果待核实', '验收', '验收通过'),
            ('机房停电风险，仓库已停电', '机房停电风险', '机房已停电'),
            ('机房停电风险，随后机房已停电', '机房停电风险', '机房已停电'),
            ('设备维护尚无完成记录', '设备维护', '设备维护仍未完成'),
            ('交期已确认？', '交期已确认', '交期已确认'),
        ]:
            with self.subTest(body=body, quote=quote):
                self.check_review(text, [(body, quote)], keep=False)

    def test_event_requires_a_matching_observation(self):
        for weak, direct, claim in [
            ('仓库已停电', '今日机房已发生断电', '机房已停电'),
            ('机房停电只是演练', '机房已发生停电', '机房已停电'),
            ('交期仍在讨论', '交货日期已敲定', '交期已经确定'),
            ('用户尚未发起投诉', '客户已正式发起投诉', '用户已投诉'),
            ('Power outage risk', 'A power outage was recorded.', 'A power outage occurred'),
            ('Possible network outage', 'The network outage was confirmed.', 'A network outage occurred'),
        ]:
            with self.subTest(weak=weak, claim=claim):
                self.check_review(claim, [weak], keep=False)
                self.check_review(claim, [direct], keep=True)
                self.check_review(claim, [weak, direct], keep=True)

    def test_same_subject_requires_its_own_evidence(self):
        for sources in [
            ['机房存在停电风险', '仓库已停电'],
            ['仓库已停电', '机房存在停电风险'],
            ['机房存在停电风险。仓库已停电。'],
        ]:
            for subject, keep in [('机房', False), ('仓库', True)]:
                with self.subTest(sources=sources, subject=subject):
                    self.check_review(subject + '已停电', sources, keep=keep)

    def test_later_confirmation_must_be_cited(self):
        risk = '机房存在停电风险'
        event = '次日机房已发生停电'
        body = risk + '。' + event + '。'
        self.check_review('机房已停电', [(body, risk)], keep=False)
        self.check_review('机房已停电', [(body, event)], keep=True)
        self.check_review('机房已停电', [body], keep=True)
        self.check_review('机房已停电', [risk, event], keep=True)
        self.check_review('供应商已确认交期', ['供应商已确认交期'], keep=True)
        self.check_review('验收通过', ['验收结果待核实', '尚不能确认验收通过'], keep=False)
        self.check_review('验收通过', ['验收结果待核实', '次日验收通过'], keep=True)

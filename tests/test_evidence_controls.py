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

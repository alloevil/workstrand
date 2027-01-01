"""Subject, requested relation and literal evidence must agree locally."""
import unittest

from backend import answer_types as shapes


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

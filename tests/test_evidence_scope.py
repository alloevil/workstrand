"""Probe questions against the real journal with a deliberately permissive reviewer."""
import json
import unittest
from unittest.mock import patch

import server as s
from backend import runtime_agent
from tests import test_hermes_only as fixtures


class QuestionBoundary(unittest.TestCase):
    def setUp(self):
        fixtures.HermesOnly.setUp(self)
        self.project = '飞鲸'
        self.question = '飞鲸的转运站目前在哪里？'
        self.old = '飞鲸的转运站定为木棉港。'
        self.new = '飞鲸不再使用木棉港。新的转运站是紫藤港。'
        self.save(self.old, self.new)

    def save(self, *bodies):
        self.rows = [dict(self.source, id='r'+str(i), day='2025-02-%02d' % (i+1),
                          p=self.project, body=t, captureMode='semantic') for i,t in enumerate(bodies)]
        self.rows.append(dict(self.rows[0], id='x', p='飞鲸二期', day='2025-05-10',
                              body='飞鲸二期的转运站目前在红枫港。'))
        self.rev = getattr(self,'rev',1) + 1
        s.dispatch('/save', dict(rev=self.rev-1, rows=self.rows), http=True)

    def ask(self, q, key, *, challenge=False, claim=None, **fields):
        self.review = self.checked = None
        def read(server, instruction, payload, schemas, invoke):
            rows = payload['records'] or invoke('look_up',dict(query=q))
            row = next(row for row in rows if row['id']==key)
            if challenge:
                self.checked = invoke('check_evidence',dict(id=key))
            ref = dict(id=key, quote=row['body'])
            return s.dump(dict(items=[dict(text=claim or row['body'], refs=[ref])]))
        def approve(instruction, payload):
            self.review = json.loads(payload)
            return s.dump(dict(verdicts=[dict(index=0, verdict='supported')],
                               coverage=[dict(part=q, indices=[0])]))
        with patch.object(runtime_agent,'run_hermes',read), patch.object(s,'chat',approve):
            z = s.dispatch('/agent',dict(project=self.project, rev=self.rev, q=q, use=True, **fields),http=True)
        self.assertFalse(z['fallback'],z.get('failureStage'))
        self.assertTrue(any(r['id']==key for r in z['records']))
        return z



    def test_unapproved_or_withdrawn_heading_cannot_reassign_a_role(self):
        old='联测由易青负责。'
        new='联测改由罗嘉负责。'
        q='联测负责人是谁？'
        for title in ['草案，未获批准','已撤销的旧安排','备选方案，待定','以下调整作废']:
            with self.subTest(title=title):
                self.save(old,new)
                self.rows[1]['title']=title
                self.rev=s.dispatch('/save',dict(rev=self.rev,rows=self.rows),http=True)['rev']
                self.assertTrue(self.ask(q,'r0',challenge=True)['items'])
                self.assertNotIn('conflict',self.checked['issues'])
                self.assertFalse(self.ask(q,'r1')['items'])

    def test_current_owner_is_checked_across_explicit_reassignments(self):
        self.save('联测由易青负责。','联测改由罗嘉负责，明天交初稿。','联测恢复由易青负责。')
        for q in ['联测由谁负责？','现在谁负责联测？']:
            with self.subTest(q=q):
                self.assertFalse(self.ask(q,'r0',validOn='2025-02-02')['items'])
                self.assertTrue(self.ask(q,'r1',validOn='2025-02-02')['items'])
                self.assertFalse(self.ask(q,'r1')['items'])
                self.assertTrue(self.ask(q,'r2')['items'])

    def test_reassignment_is_not_an_extra_positive_vote_for_the_old_owner(self):
        q='调试由谁负责？'
        old='调试由许庭负责。'
        new='调试改由孟乔负责。'
        self.save(old,new)
        for checked in (False,True):
            res=self.ask(q,'r0',challenge=checked)
            self.assertFalse(res['items'])
            if checked:
                self.assertIn('conflict',self.checked['issues'])
        self.assertTrue(self.ask(q,'r1')['items'])
        for bounds in [dict(ids=['r0']),dict(validOn='2025-02-01')]:
            self.assertTrue(self.ask(q,'r0',**bounds)['items'])
        self.assertTrue(self.ask('调试最初由谁负责？','r0')['items'])
        for other in ['如果验收通过，调试改由孟乔负责。','联调改由孟乔负责。',
                      '调试改由许庭负责。','调试改由孟乔负责，前提是主任批准。',
                      '调试负责人未改为孟乔。','调试负责人改为孟乔？']:
            with self.subTest(other=other):
                self.save(old,other)
                self.assertTrue(self.ask(q,'r0')['items'])
        self.save(old,new,'调试改由许庭负责。')
        self.assertTrue(self.ask(q,'r2')['items'])

    def test_correction_must_share_the_requested_subject_and_relation(self):
        q='开箱负责人是谁？'
        self.save('开箱负责人是许庭。','更正：开箱负责人是方云。')
        self.assertFalse(self.ask(q,'r0')['items'])
        self.assertTrue(self.ask(q,'r1')['items'])
        self.save('开箱负责人是许庭。','开箱时间改为周五。')
        self.assertTrue(self.ask(q,'r0')['items'])
        self.save('开箱负责人是许庭。','开箱负责人改为许庭。')
        self.assertTrue(self.ask(q,'r0')['items'])

    def test_withdrawn_destination_cannot_be_promoted_to_current(self):
        for check in (True,False):
            z = self.ask(self.question,'r0',challenge=check)
            self.assertFalse(z['items'])
            if check:
                self.assertIn('conflict',self.checked['issues'])
                self.assertIn('r1',[r['id'] for r in self.checked['records']])
            self.assertFalse(any(c.get('candidateSelection') for c in z['candidates'] if c['id']=='r0'))
        self.assertTrue(self.ask(self.question,'r1')['items'])

    def test_history_and_explicit_selection_are_isolated(self):
        for extra in (dict(validOn='2025-02-01'),dict(ids=['r0'])):
            self.assertTrue(self.ask(self.question,'r0',**extra)['items'])
            self.assertNotIn('紫藤港',str(self.review))
        self.assertTrue(self.ask('飞鲸的转运站最初设在哪里？','r0')['items'])

    def test_rival_is_visible_to_reviewer_but_not_a_substitute_for_a_citation(self):
        self.save(self.old, '飞鲸的转运站尚有争议，等待确认。')
        self.ask(self.question,'r0',challenge=True)
        self.assertEqual([r['id'] for r in self.review['records']], ['r0'])
        self.assertEqual([r['id'] for r in self.review['counterevidence']], ['r1'])
        self.assertNotIn('红枫港',str(self.review))

    def test_distinct_object_and_reinstatement(self):
        self.save(self.old, '飞鲸的仓库不再使用木棉港。')
        self.assertTrue(self.ask(self.question,'r0')['items'])
        self.save(self.old,self.new, '飞鲸的转运站恢复使用木棉港。')
        self.assertTrue(self.ask(self.question,'r2')['items'])

    def test_no_recent_diary_as_fake_evidence(self):
        result = s.dispatch('/agent',dict(q='Which city hosted the marathon?',project=self.project,rev=self.rev))
        self.assertEqual(result['records'], [])

    def test_project_match_beats_prefix(self):
        result = s.dispatch('/agent',dict(q=self.question,rev=self.rev))
        self.assertEqual([r['id'] for r in result['records'][:2]], ['r1','r0'])

    def test_unrelated_or_negated_cancellation_is_not_a_revocation(self):
        self.save('V53 组没有取消巡演。','V35 组已取消巡演。')
        self.assertTrue(self.ask('V53 组取消巡演了吗？','r0')['items'])
        self.save(self.old,'飞鲸的转运站没有取消木棉港。')
        self.assertTrue(self.ask(self.question,'r0')['items'])

    def test_exact_citation_does_not_justify_changed_assertion(self):
        for q,good,bad in [
          ('调度窗口是谁批准的？','本次调度窗口由万歆批准。','本次调度窗口由易翔批准。'),
          ('调度窗口几点开始？','调度窗口定在上午9:32开始。','调度窗口定在上午9:52开始。'),
          ('调度窗口为什么推迟？','调度窗口推迟是因为冷却故障。','调度窗口推迟是因为原料缺货。'),
          ('Who approved dispatch?','Dispatch was approved by Sally Cohen.','Dispatch was approved by Aaron Lowe.'),
          ('调度窗口确定了吗？','调度窗口尚未确定。','调度窗口已经确定。')]:
            with self.subTest(q=q):
                self.save(good)
                self.assertTrue(self.ask(q,'r0')['items'])
                self.assertFalse(self.ask(q,'r0',claim=bad)['items'])

    def test_literal_from_neighbouring_subject(self):
        for q,good,bad in [
          ('冬季班什么时候开课？','冬季班开课日期是十月一日。','夏季班开课日期是五月二日。'),
          ('G楼的值班员是谁？','G楼值班员是卫宁。','F楼值班员是齐安。'),
          ('第四组巡演要几天？','第四组巡演需要三天。','第七组巡演需要四天。'),
          ('Who checked the invoices?', 'Evelyn checked the invoices.', 'Martha checked the manifests.'),
          ('What is the limit for small boxes?', 'Small boxes have a limit of fifteen.', 'Large boxes have a limit of eleven.')]:
            with self.subTest(q=q):
                self.save(good,bad)
                self.assertTrue(self.ask(q,'r0')['items'])
                self.assertFalse(self.ask(q,'r1')['items'])

    def test_true_statement_that_cannot_fill_requested_slot(self):
        for q,good,bad in [
          ('装车排期最终定在哪天？','装车排期最终改到五月二十日。','装车排期原定五月十二日。'),
          ('装车费金额是多少？','装车费已支付三百元。','装车费已支付。'),
          ('礼堂是哪天启用的？','礼堂于周一启用。','礼堂启用活动由王雨承办。'),
          ('试制实际上哪天通过验收？','试制五月二日验收通过。','试制改到五月一日验收。')]:
            with self.subTest(q=q):
                self.save(good,bad)
                self.assertTrue(self.ask(q,'r0')['items'])
                self.assertFalse(self.ask(q,'r1')['items'])

    def test_no_veto_on_short_answer_or_express_uncertainty(self):
        self.save('厂房施工的日期还未确定。')
        self.assertTrue(self.ask('厂房施工是哪天？','r0')['items'])
        self.save('厂房施工负责人是谢可。')
        self.assertTrue(self.ask('厂房施工负责人是谁？','r0',claim='谢可')['items'])

    def test_current_place_tracks_named_plan_not_conditional_or_other_place(self):
        first = '冬青计划的接待处定为天星馆。'
        q = '冬青计划的接待处现在在哪里？'
        for change,kept in [
            ('冬青计划不再使用天星馆。新的接待处是银杏楼。',False),
            ('冬青计划的接待处从天星馆改为银杏楼。',False),
            ('如果装修延期，冬青计划不再使用天星馆。接待处仍在评估。',True),
            ('春藤计划不再使用天星馆。新的接待处是银杏楼。',True),
            ('冬青计划的接待处仍设在天星馆，春藤计划不再使用天星馆。',True),
            ('春藤计划仍在天星馆，冬青计划不再使用天星馆。接待处将重新安排。',False)]:
            with self.subTest(change=change):
                self.save(first,change)
                self.assertEqual(bool(self.ask(q,'r0')['items']),kept)

    def test_superseded_measurement_and_current_confirmation(self):
        self.save('甲线润滑间隔定为40小时。','甲线润滑间隔从40小时改为50小时。')
        q = '甲线润滑间隔现在是多少小时？'
        self.assertFalse(self.ask(q,'r0')['items'])
        self.assertTrue(self.ask(q,'r1')['items'])
        self.assertTrue(self.ask(q,'r0',validOn='2025-02-01')['items'])

    def test_project_label_alone_is_not_a_match_for_an_unrelated_question(self):
        self.save('预热到第二阶段，记录速度。','今日清点备件。')
        for opts in ({},dict(project=self.project)):
            z=s.dispatch('/agent',dict(rev=self.rev,q='飞鲸的观测卫星多少钱？',**opts))
            self.assertEqual(z['records'], [])
        self.assertTrue(s.dispatch('/agent',dict(rev=self.rev,q='飞鲸'))['records'])

    def test_explicit_project_scope_prefers_a_relevant_correction(self):
        self.save('联调窗口暂定上午，联调窗口审批由何工跟进。',
                  '更正，联调窗口改为下午。')
        z=s.dispatch('/agent',dict(rev=self.rev,project=self.project,q='飞鲸的联调窗口审批时间？'))
        self.assertEqual(z['records'][0]['id'],'r1')

    def test_project_only_does_not_fill_a_location_query(self):
        self.save('仓库刚刚开放。','盘点工作结束。')
        for opts in ({},dict(project=self.project)):
            for q in ('飞鲸的第三方云平台在哪里部署？','飞鲸的第三方云平台有哪些？'):
                z=s.dispatch('/agent',dict(rev=self.rev,q=q,**opts))
                self.assertEqual(z['records'], [])

    def test_implicit_scope_can_find_correction_without_repeating_project(self):
        self.save('联调窗口暂定上午，联调窗口审批由何工跟进。','更正，联调窗口改为下午。')
        z=s.dispatch('/agent',dict(rev=self.rev,project=self.project,q='联调窗口审批时间？'))
        self.assertEqual(z['records'][0]['id'],'r1')

    def test_single_changed_argument_with_copied_number_or_action(self):
        for q,good,bad in [
          ('印刷纸板到货几箱？','第二批包装纸板到货八十箱。','第二批印刷纸板到货八十箱。'),
          ('Who ordered the forms?', 'Asha ordered the stamps.', 'Asha ordered the forms.'),
          ('What delayed the orange shipment?', 'The lime shipment was delayed by fog.',
             'The orange shipment was delayed by fog.'),
          ('What is the current binding voltage?', 'Units were capped at 46 volts.',
             'Units are now capped at 46 volts.')]:
            with self.subTest(q=q):
                self.save(good)
                self.assertFalse(self.ask(q,'r0',ids=['r0'],claim=bad)['items'])

    def test_competing_values_are_scoped_to_the_metric(self):
        q='冷库最高温度是多少？'
        self.save('调度确认冷库最高温度为8℃。','质控确认冷库最高温度为5℃。','质控确认冷库最低温度为2℃。')
        # A later original is not necessarily a supersession: dates must be identical here.
        for r in self.rows[:3]:
            r['day']='2025-03-01'
        s.dispatch('/save',dict(rev=self.rev,rows=self.rows),http=True)
        self.rev+=1
        rejected=self.ask(q,'r0',challenge=True)
        self.assertIn('r1',[r['id'] for r in self.checked['records']])
        self.assertNotIn('r2',[r['id'] for r in self.checked['records']])
        self.assertFalse(rejected['items'])
        self.assertTrue(self.ask(q,'r0',ids=['r0'])['items'])
        self.assertTrue(self.ask('冷库最低温度是多少？','r2')['items'])

    def test_open_work_sources_include_followups_despite_unrelated_notes(self):
        self.save('待办：我来排版参会名单\n待办：我负责寄出场地合同',
                  '参会名单改由林牧排版。','场地合同已经寄出，等待签收。',
                  *['日常差旅费报销。']*7)
        z=s.dispatch('/agent',dict(rev=self.rev,project=self.project,q='飞鲸项目还有哪些待办？'))
        found={r['id'] for r in z['records']}
        self.assertTrue({'r0','r1','r2'}<=found,found)
        self.assertFalse(z['items'])
        z=s.dispatch('/agent',dict(rev=self.rev,project=self.project,q='飞鲸项目还有哪些待办？',
                                   validOn='2025-02-01'))
        self.assertEqual([r['id'] for r in z['records']],['r0'])

    def test_time_question_can_include_separate_supporting_context(self):
        self.save('北岛演示将在周三进行。','北岛演示需要全员出席。')
        q='北岛演示何时进行？'
        records=[dict(r,closed=[]) for r in self.rows[:2]]
        items=[dict(text=r['body'],refs=[dict(id=r['id'],quote=r['body'])]) for r in records]
        def review(instruction,payload):
            return s.dump(dict(verdicts=[dict(index=i,verdict='supported') for i in range(2)],
                               coverage=[dict(part=q,indices=[0,1])]))
        with patch.object(s,'chat',review):
            outcome=s.intel.adjudicate(s,dict(items=items,omitted=0),records,{},None,question=q)
        self.assertEqual(outcome['items'],items)

    def test_do_not_read_a_negated_or_different_withdrawal_as_a_revocation(self):
        q='山川仓目前使用哪个系统？'
        for note,blocked in [
                ('山川仓未取消飞鱼系统。',False),
                ('山川仓没有取消飞鱼系统。',False),
                ('山川仓继续执行。海岸仓不再使用飞鱼系统。',False),
                ('山川仓不再使用飞鱼系统。',True),
                ('如果预算收紧，山川仓不再使用飞鱼系统。',False)]:
            with self.subTest(note=note):
                self.save('山川仓使用飞鱼系统。',note)
                self.assertEqual(not self.ask(q,'r0')['items'],blocked)

    def test_calendar_admits_partial_dates(self):
        for q,statement in [('何时交付？','将于下半年交付。'),
                            ('When is the review?', 'The review takes place in July.'),
                            ('测试何时安排？','测试安排在第二季度。')]:
            with self.subTest(statement=statement):
                self.save(statement)
                self.assertTrue(self.ask(q,'r0',ids=['r0'])['items'])

    def test_context_does_not_drop_unlabelled_promises_or_acknowledgements(self):
        self.save('我明天发出门票报价单。','待办：提交海报初稿','海报初稿改由陈同提交。',
                  '门票报价单已收到。')
        z=s.dispatch('/agent',dict(rev=self.rev,project=self.project,q='飞鲸还有哪些待办？'))
        self.assertEqual({r['id'] for r in z['records']},{'r0','r1','r2','r3'})

    def test_inserted_and_deleted_digits_are_not_paraphrases(self):
        for claim,accepted in [('本批新增了390个中转站。',False),('本批新增了39个中转站。',True),
                               ('本批新增了39.0个中转站。',True), ('本批新增了3个中转站。',False)]:
            with self.subTest(claim=claim):
                self.save('本批新增了39个中转站。')
                z=self.ask('本批新增了多少个中转站？','r0',claim=claim)
                self.assertEqual(bool(z['items']),accepted)

    def test_matching_measurements_keep_named_subject_and_temperature_units(self):
        q='北门库的温控上限是多少？'
        self.save('北门库确认温控上限为7摄氏度。','南门库确认温控上限为5摄氏度。',
                  '北门库确认温控上限为5℃。')
        for r in self.rows[:3]:
            r['day']='2025-02-01'
        s.dispatch('/save',dict(rev=self.rev,rows=self.rows),http=True)
        self.rev+=1
        single=self.ask(q,'r0',ids=['r0','r1'])
        self.assertTrue(single['items'])
        self.assertFalse(self.ask(q,'r1',ids=['r1'])['items'])
        self.assertFalse(self.ask(q,'r0',challenge=True)['items'])
        self.assertEqual({r['id'] for r in self.checked['records']},{'r0','r2'})

    def test_calendar_distinguishes_modals_from_partial_dates(self):
        for text,accepted in [
                ('The review may proceed.',False), ('It may have been moved.',False),
                ('May we move the review?',False), ('The review starts in May.',True),
                ('The review is May 12.',True), ('May.',True),
                ('定于春节交付。',True), ('将于中秋节交付。',True),
                ('交付节奏已调整。',False), ('已核对交付细节。',False)]:
            with self.subTest(text=text):
                self.save(text)
                q='When is the review?' if text.isascii() else '什么时候交付？'
                self.assertEqual(bool(self.ask(q,'r0',ids=['r0'])['items']),accepted)

    def test_modified_subject_remains_scoped_to_the_withdrawing_clause(self):
        for qualifier in ('目前','当前','正在','已','现在'):
            for warehouse,blocked in [('北门仓',True),('南门仓',False)]:
                with self.subTest(qualifier=qualifier,warehouse=warehouse):
                    self.save('北门仓'+qualifier+'使用飞鱼系统。','北门仓继续执行。'+warehouse+'不再使用飞鱼系统。')
                    z=self.ask('北门仓现在使用哪个系统？','r0',challenge=True)
                    self.assertEqual(not z['items'],blocked)

    def test_cjk_numeric_spacing_and_month_roles(self):
        for question,quote,accepted in [
                ('入口在几号门？','当日入口在 9 号门。',True),
                ('临时车位在几号？','临时车位在 61 号。',True),
                ('确认何时到货？','预计 6 月底到货。',True),
                ('When is the audit?','May is the audit month.',True),
                ('When is the audit?','May is the auditor.',False),
                ('When is the audit?','The auditor may confirm the month.',False)]:
            with self.subTest(quote=quote):
                self.save(quote)
                self.assertEqual(bool(self.ask(question,'r0',ids=['r0'])['items']),accepted)

    def test_numbered_locations_cannot_answer_a_when_question(self):
        for note,expected in [('提货地点在 11 号门。',False), ('提货地点在三号楼。',False),
                              ('提货地点在12号仓库。',False), ('提货地点在5号站台。',False),
                              ('11 号提货。',True), ('定于11号在3号楼提货。',True),
                              ('在 11 号门等，下午提货。',True), ('提货定于 3 月 11 日。',True)]:
            with self.subTest(note=note):
                self.save(note)
                z=self.ask('什么时候提货？','r0',ids=['r0'])
                self.assertEqual(bool(z['items']),expected)

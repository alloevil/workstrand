"""Exercise the candidate-to-answer boundary with SQLite and scripted model replies."""
import json
import unittest
from unittest.mock import patch

import server as s
from backend import runtime_agent
from tests import test_hermes_only as fixtures


class VerifiedQA(unittest.TestCase):
    def setUp(self):
        fixtures.HermesOnly.setUp(self)
        self.question = '西港改造的复核周期是多久？'
        self.sentences = ['西港改造每月复核一次。', '东港例会改至周三。']
        self.row = dict(self.source, title='例会纪要', body='\n'.join(self.sentences))
        self.rev = 2
        s.update(dict(rev=1, rows=[self.row]))
        tokens = patch.object(s, 'CANDIDATE_REVIEWS', s.CandidateReviews())
        tokens.start()
        self.addCleanup(tokens.stop)

    def select(self):
        def read(server, instruction, payload, schemas, invoke):
            hint, = payload['records']
            self.assertEqual(hint['id'], 'external:sag')
            row, = invoke('look_up', dict(query=hint['body']))
            invoke('check_evidence', dict(id=row['id']))
            return s.dump(dict(items=[], abstain=True))

        with patch.object(s, 'MODE', 'sag-fast'), patch.object(s, 'sag', return_value='西港改造'), \
                patch.object(runtime_agent, 'run_hermes', read), patch.object(s, 'chat') as review:
            first = s.dispatch('/agent', dict(q=self.question, rev=self.rev, use=True, sag=True, sagContext=True),
                               http=True)
        review.assert_not_called()
        self.assertEqual(first['delivery'], 'candidates')
        self.assertEqual(first['items'], [])
        card, = first['candidates']
        self.assertEqual(card['body'], self.row['body'])
        return dict(q=self.question, project=card['p'], ids=[card['id']], rev=first['revision'],
                    use=True, previous=[], candidateSelection=card['candidateSelection'])

    def answer(self, lines, indices, *, review_override=None, request=None):
        request = request or self.select()

        def read(server, instruction, payload, schemas, invoke):
            row, = payload['records']
            self.assertEqual(row['id'], request['ids'][0])
            self.assertEqual(row['body'], self.row['body'])
            items = [dict(text=self.sentences[n-1], refs=[dict(id=row['id'], line=n)]) for n in lines]
            return s.dump(dict(items=items, abstain=not items))

        def review(instruction, raw):
            packet = json.loads(raw)
            self.assertEqual(packet['question'], self.question)
            self.assertEqual([item['refs'][0]['quote'] for item in packet['claims']],
                             [self.sentences[n-1] for n in lines])
            if review_override is not None:
                return review_override
            votes = [dict(index=i, verdict='supported') for i in range(len(lines))]
            return s.dump(dict(verdicts=votes, coverage=[dict(part=packet['questionParts'][0], indices=indices)]))

        with patch.object(s, 'sag') as sag, patch.object(runtime_agent, 'run_hermes', read), \
                patch.object(s, 'chat', side_effect=review) as check:
            result = s.dispatch('/agent', request, http=True)
        sag.assert_not_called()
        self.assertEqual(check.call_count, int(bool(lines)))
        return result

    def test_supported_and_relevant(self):
        result = self.answer([1], [0])
        self.assertEqual(result['delivery'], 'answered')
        self.assertEqual(result['items'], [dict(text=self.sentences[0], refs=[dict(id='a', quote=self.sentences[0])])])

    def test_supported_but_unrelated(self):
        result = self.answer([2], [])
        self.assertEqual(result['items'], [])
        self.assertEqual(result['delivery'], 'rejected')
        self.assertEqual(result['omitted'], 1)

    def test_only_the_relevant_claim_survives(self):
        result = self.answer([2, 1], [1])
        self.assertEqual([item['text'] for item in result['items']], self.sentences[:1])
        self.assertEqual(result['omitted'], 1)
        self.assertEqual(result['delivery'], 'partial')

    def test_preloaded_original_counts_as_read_on_abstention(self):
        result = self.answer([], [])
        self.assertEqual(result['delivery'], 'insufficient')
        self.assertEqual(result['failureStage'], '')
        self.assertEqual(result['audit'], [])

    def test_malformed_review_does_not_authorize_a_selected_claim(self):
        vote = dict(index=0, verdict='supported')
        bad_part = dict(part='东港', indices=[0])
        bad_index = dict(part=self.question, indices=[False])
        for reply in [dict(items=[]), dict(verdicts=[vote], coverage=[bad_part]),
                      dict(verdicts=[vote], coverage=[bad_index])]:
            with self.subTest(reply=reply):
                result = self.answer([1], [0], review_override=s.dump(reply))
                self.assertEqual(result['items'], [])
                self.assertEqual(result['failureStage'], 'review format')
                self.assertEqual(result['delivery'], 'unavailable')

    def test_common_character_cannot_bind_a_claim_to_the_question(self):
        vote = dict(index=0, verdict='supported')
        for span in ('港', '改造', '复核周期'):
            with self.subTest(span=span):
                reply = dict(verdicts=[vote], coverage=[dict(part=span, indices=[0])])
                result = self.answer([2], [0], review_override=s.dump(reply))
                self.assertEqual(result['items'], [])
                self.assertNotEqual(result['delivery'], 'answered')

    def test_measurements_bind_to_their_reviewed_subquestion(self):
        rows = ['外壳由杜工负责。', '外壳厚度为3毫米，面板厚度为5毫米。']
        s.update(dict(rev=2,rows=[dict(self.row,body='\n'.join(rows))]))
        parts = ['外壳由谁负责', '外壳厚度是多少']
        question = '？'.join(parts)+'？'
        vote = dict(verdicts=[dict(index=i,verdict='supported') for i in range(2)],
                    coverage=[dict(part=part,indices=[i]) for i,part in enumerate(parts)])
        for answer,expected in [('3毫米','answered'),('5毫米','partial')]:
            items=[dict(text=value,refs=[dict(id='a',line=i+1)]) for i,value in enumerate(['杜工',answer])]
            with self.subTest(answer=answer), patch.object(runtime_agent,'run_hermes',
                    return_value=s.dump(dict(items=items))), patch.object(s,'chat',return_value=s.dump(vote)):
                result=s.dispatch('/agent',dict(q=question,rev=3,ids=['a'],project=self.row['p'],use=True))
                self.assertEqual(result['delivery'],expected)
                self.assertEqual([item['text'] for item in result['items']],
                                 ['杜工',answer] if expected=='answered' else ['杜工'])
                self.assertEqual(result['missing'],[] if expected=='answered' else [parts[1]])

    def test_unregistered_subject_swap_cannot_borrow_a_verbatim_clause(self):
        source = ['二号冷柜停用是因为门封破裂。', 'The quartz spindle runs at 820 rpm.',
                  '一号冷柜今早停用。原因是电源模块进水。', '东侧风机停用是因为雨水渗入。']
        s.update(dict(rev=2,rows=[dict(self.row,body='\n'.join(source))]))
        why = '一号冷柜为什么停用？'
        speed = 'How fast does the ceramic spindle run?'
        for line, question, answer, keep in [
                (1,why,'一号冷柜停用是因为门封破裂。',False),
                (1,why,'门封破裂',False),
                (1,why,source[0],False),
                (1,'二号冷柜为什么停用？','门封破裂',True),
                (1,'一号冷柜和二号冷柜的情况如何？',source[0],True),
                (2,speed,'The ceramic spindle runs at 820 rpm.',False),
                (2,speed,'820 rpm',False),
                (2,'How fast does the spindle run?','820 rpm',True),
                (1,'二号冷柜为什么停用？',source[0],True),
                (2,'How fast does the quartz spindle run?',source[1],True),
                (3,why,'因为电源模块进水。',True),
                (4,'西侧风机为什么停用？','西侧风机停用是因为雨水渗入。',False),
                (4,'东西两侧风机的情况如何？',source[3],True)]:
            vote=dict(verdicts=[dict(index=0,verdict='supported')],
                      coverage=[dict(part=question,indices=[0])])
            reply=dict(items=[dict(text=answer,refs=[dict(id='a',line=line)])])
            with self.subTest(line=line,question=question), patch.object(runtime_agent,'run_hermes',
                    return_value=s.dump(reply)),patch.object(s,'chat',return_value=s.dump(vote)):
                result=s.dispatch('/agent',dict(q=question,rev=3,ids=['a'],project=self.row['p'],use=True))
                self.assertEqual(bool(result['items']),keep)
                if not keep:
                    self.assertEqual(result['rejections'].get('object_binding'),1)
                self.assertFalse(result['fallback'])

    def test_single_citation_cannot_silently_exchange_an_identifier_or_argument(self):
        cases = [
            ('R31 线装配需几人？','R13 线装配需 12 人。','R31 线装配需 12 人。',False),
            ('R31 线装配需几人？','R13 线装配需 12 人。','12 人',False),
            ('How many people worked on R31 finishing?', 'R31 线组装需要 12 人。','R31 线喷涂需要 12 人。',False),
            ('How many people worked on R31 finishing?', 'R31 线喷涂需要 12 人。','R31 线喷涂需要 12 人。',True),
            ('What time is the briefing?', 'A briefing starts at noon.', 'The briefing starts at noon.',True),
            ('Which people sent a notice?', 'The customer sent a notice.', 'The client sent a notice.',True),
            ('二号风扇何时更换？', '2号风扇下周更换。','二号风扇下周更换。',True),
            ('R31 线装配需几人？','R31 线装配需 12 人。','12 人',True),
            ('R31 与 R13 线各需几人？','R13 线装配需 12 人。','R13 线装配需 12 人。',True),
            ('A区的值班员是谁？','B区的值班员是阿城。','A区的值班员是阿城。',False),
            ('第4批托盘有多少件？','第2批托盘有五件。','第4批托盘有五件。',False),
            ('第三批托盘有多少件？','第二批托盘有五件。','第三批托盘有五件。',False),
            ('何时向北馆发运？','明天向南馆发运。','明天向北馆发运。',False),
            ('R31 线的喷涂产量是多少？','R31 线的组装产量为60件。','R31 线的喷涂产量为60件。',False),
            ('R31 线的装配产量是多少？','R31 线的装配产量为60件。','R31 线的装配产量是60件。',True),
            ('Who packed the screws?', 'Liam packed the nuts.', 'Liam packed the screws.',False),
            ('Who packed the screws?', 'Liam packed the screws.', 'Liam',True),
            ('What is the limit for cedar pallets?', 'Oak pallets have a limit of 32 kilograms.',
             'Cedar pallets can hold 32 kilograms.',False),
            ('What is the limit for cedar pallets?', 'Cedar pallets have a limit of 32 kilograms.',
             'Cedar pallets can hold 32 kilograms.',True),
            ('R31 线装配需几人？','R31 线（又称R13线）装配需 12 人。','R31 线装配需 12 人。',True),
            ('R31 线何时延期交货？','R31 线推迟交货至下周。','R31 线延期交货至下周。',True),
            ('R31 线是否已启动？','R31 线已经启动。','R31 线已启动。',True),
            ('何时实施？','计划于明天开展工作。','预计明天开展工作。',True),
        ]
        rows = [dict(self.row,id=str(i),body=body) for i,(_,body,_,_) in enumerate(cases)]
        s.update(dict(rev=2,rows=rows))
        for i,(q,body,answer,keep) in enumerate(cases):
            vote = dict(verdicts=[dict(index=0,verdict='supported')],coverage=[dict(part=q,indices=[0])])
            reply = dict(items=[dict(text=answer,refs=[dict(id=str(i),quote=body)])])
            with self.subTest(q=q,answer=answer,body=body), patch.object(
                    runtime_agent,'run_hermes',return_value=s.dump(reply)),patch.object(
                    s,'chat',return_value=s.dump(vote)) as review:
                result=s.dispatch('/agent',dict(q=q,rev=3,ids=[str(i)],project=self.row['p'],use=True))
                self.assertFalse(result['fallback'])
                self.assertEqual(bool(result['items']),keep,result['rejections'])
                if not keep and result['rejections'].get('object_binding'):
                    review.assert_not_called()

    def test_unregistered_subjects_bind_short_answers_without_confusing_number_formats(self):
        cases = [
            ('北苑库房谁负责？', '南苑库房由小方负责。', '小方', False),
            ('分拣线A处于哪个阶段？', '分拣线B进入试运行阶段。', '试运行', False),
            ('甲组工单是否已完成？', '乙组工单已完成。', '已完成', False),
            ('北苑库房谁负责？', '目前北苑库房由小方负责。', '小方', True),
            ('北苑库房谁负责？', '该库房由小方负责。', '小方', True),
            ('分拣线Ａ处于哪个阶段？', '分拣线A进入试运行阶段。', '试运行', True),
            ('甲组工单是否已完成？', '甲组工单已完成。', '已完成', True),
            ('北苑库房和南苑库房分别谁负责？', '南苑库房由小方负责。', '南苑库房由小方负责。', True),
        ]
        for asked, cited, keep in [('2','二',True), ('十','10',True), ('12','十二',True),
                                    ('九十九','99',True), ('0','〇',True), ('02','二',False),
                                    ('02','02',True), ('二','一',False)]:
            cases.append((asked+'号机床谁负责？', cited+'号机床由小方负责。', '小方', keep))
        rows = [dict(self.row, id=str(i), body=body) for i, (_,body,_,_) in enumerate(cases)]
        s.update(dict(rev=2, rows=rows))
        for i, (q, body, answer, keep) in enumerate(cases):
            vote = dict(verdicts=[dict(index=0, verdict='supported')], coverage=[dict(part=q, indices=[0])])
            reply = dict(items=[dict(text=answer, refs=[dict(id=str(i), quote=answer)])])
            with self.subTest(question=q, source=body), patch.object(
                    runtime_agent, 'run_hermes', return_value=s.dump(reply)), patch.object(
                    s, 'chat', return_value=s.dump(vote)) as review:
                result = s.dispatch('/agent', dict(q=q, rev=3, ids=[str(i)], project=self.row['p'], use=True))
                self.assertFalse(result['fallback'])
                self.assertEqual(bool(result['items']), keep, result['rejections'])
                if not keep:
                    review.assert_not_called()
                    self.assertEqual(result['rejections'].get('object_binding'), 1)

    def test_single_reason_cannot_be_copied_from_a_near_namesake(self):
        # Only plain text is available. Even a unanimous vote cannot move a
        # reason to another subject. Retain omissions, comparisons and aliases.
        sources = [
            '青石卡片因折痕明显决定推迟出库。',
            '决定推迟出库青石芯片，因为引脚需复查。',
            '外环封样提前原因是雨季将至。',
            '内圈（又名内环）封样提前原因是装配窗口缩短。',
            '青石芯片已推迟出库。原因是要补做振动试验。',
            '外壳和内壳封样提前，原因是共用排期。',
            '青石芯片因引脚氧化推迟发货。',
            '下环封样提前，原因是备料齐套。',
            '内环未提前封样，排期已确认。',
            '内环提前封样原因是到货提前，外环封样按原计划执行。',
            '冷库B停运的原因是空压机故障。',
            '分站P-27停机的原因是管线检修。',
        ]
        s.update(dict(rev=2,rows=[dict(self.row,body='\n'.join(sources))]))
        why = '为什么推迟出库青石芯片？'
        ring = '内环提前封样的原因是什么？'
        for line, question, answer, keep in [
                (1,why,'推迟出库青石芯片的原因是折痕明显。',False),
                (1,why,'折痕明显。',False),
                (2,why,'引脚需复查。',True),
                (3,ring,'内环提前封样的原因是雨季将至。',False),
                (3,'请问内环为什么提前封样？','因为雨季将至。',False),
                (3,'外环提前封样的原因是什么？','雨季将至。',True),
                (3,'内环和外环分别为何提前封样？','外环因为雨季将至而提前封样。',True),
                (4,ring,'装配窗口缩短。',True),
                (5,why,'要补做振动试验。',True),
                (6,'内壳提前封样的原因是什么？','共用排期。',True),
                (7,why,'引脚氧化。',True),
                (8,ring,'备料齐套。',False),
                (8,'下环为何提前封样？','备料齐套。',True),
                (9,'内环为什么未提前封样？','内环未提前封样。',True),
                (10,ring,'到货提前。',True),
                (11,'冷库A为什么停运？','空压机故障。',False),
                (11,'冷库Ｂ为什么停运？','空压机故障。',True),
                (11,'冷库为什么停运？','空压机故障。',True),
                (12,'分站P-72停机的原因是什么？','管线检修。',False),
                (12,'分站P-27为什么停机？','管线检修。',True)]:
            vote=dict(verdicts=[dict(index=0,verdict='supported')],
                      coverage=[dict(part=question,indices=[0])])
            reply=dict(items=[dict(text=answer,refs=[dict(id='a',line=line)])])
            with self.subTest(line=line,question=question,answer=answer), patch.object(
                    runtime_agent,'run_hermes',return_value=s.dump(reply)), patch.object(
                    s,'chat',return_value=s.dump(vote)) as review:
                result=s.dispatch('/agent',dict(q=question,rev=3,ids=['a'],project=self.row['p'],use=True))
                self.assertFalse(result['fallback'])
                self.assertEqual(bool(result['items']),keep)
                if not keep:
                    review.assert_not_called()
                    self.assertEqual(result['rejections'].get('object_binding'),1)

    def test_reason_needs_an_anchor_among_its_own_citations(self):
        docs = {'a':'右盖复检推迟的原因是检具损坏。', 'b':'左盖复检推迟的原因是涂层未干。',
                'c':'右盖造成复检推迟的原因尚待核实。', 'd':'左盖也因检具损坏推迟复检。',
                'e':'左盖未推迟复检，原因是已返工。', 'f':'左盖推迟复检的原因是检具损坏。'}
        rows = [dict(self.row,id=k,body=v,p='另一项目' if k=='f' else self.row['p']) for k,v in docs.items()]
        s.update(dict(rev=2,rows=rows))
        q = '左盖推迟复检的原因是什么？'
        for ids, answer, keep in [('a','检具损坏',False), ('ab','检具损坏',False),
                                  ('ba','左盖推迟复检的原因是检具损坏。',False),
                                  ('ba','涂层未干',True), ('ab','涂层未干',True),
                                  ('ad','检具损坏',True), ('c','尚待核实',True)]:
            refs = [dict(id=k,quote='检具损坏') if k=='a' else dict(id=k,line=1) for k in ids]
            vote=dict(verdicts=[dict(index=0,verdict='supported')],coverage=[dict(part=q,indices=[0])])
            reply=dict(items=[dict(text=answer,refs=refs)])
            with self.subTest(ids=ids,answer=answer), patch.object(runtime_agent,'run_hermes',
                    return_value=s.dump(reply)), patch.object(s,'chat',return_value=s.dump(vote)):
                result=s.dispatch('/agent',dict(q=q,rev=3,ids=list('abcde'),project=self.row['p'],use=True))
                self.assertEqual(bool(result['items']),keep)
                self.assertFalse(result['fallback'])
                if not keep:
                    self.assertEqual(result['rejections'].get('object_binding'),1)

    def test_denials_and_reasons_stay_on_the_named_activity(self):
        notes = ['西仓没有发生冷凝。', '后桥尚未开始复检。', '前桥复检未开始。',
                 '橙塔磨损。该塔因超载停运。', '红塔停运，因为缺水。', '橙塔今天再次停运。',
                 '岩谷纸带复核的原因是宽度异常。', '该仓尚未发生积水。',
                 '西仓今天没有发生积水。', '枫桥延迟封样的原因是修模。']
        rows = [dict(self.row,id=str(i),body=body) for i,body in enumerate(notes)]
        s.update(dict(rev=2,rows=rows))
        why = '橙塔为什么停运？'
        check = '前桥复检是否开始？'
        for ids, q, answer, short, keep in [
                ('0','东仓是否发生冷凝？','东仓未发生冷凝。',None,False),
                ('0','西仓是否发生冷凝？','西仓未发生冷凝。',None,True),
                ('1',check,'前桥复检尚未开始。',None,False),
                ('1',check,'前桥尚未开始复检。',None,False),
                ('2',check,'复检尚未开始。',None,True),
                ('1','前桥和后桥复检进展如何？','后桥复检尚未开始。',None,True),
                ('7','东仓是否发生积水？','东仓尚未发生积水。',None,True),
                ('3',why,'超载','超载',True),
                ('4',why,'缺水','缺水',False),
                ('45',why,'橙塔因缺水停运。',None,False),
                ('6','岩谷胶带复核的原因是什么？','宽度异常。',None,False),
                ('6','岩谷纸带复核的原因是什么？','宽度异常。',None,True),
                ('8','西仓是否发生积水？','西仓未发生积水。',None,True),
                ('8','东仓是否发生积水？','尚未发生积水。',None,False),
                ('9','枫桥为什么推迟封样？','修模。',None,True)]:
            refs=[dict(id=k,quote=short) if short else dict(id=k,line=1) for k in ids]
            vote=dict(verdicts=[dict(index=0,verdict='supported')],coverage=[dict(part=q,indices=[0])])
            reply=dict(items=[dict(text=answer, refs=refs)])
            with self.subTest(ids=ids,answer=answer,q=q), patch.object(runtime_agent,'run_hermes',
                    return_value=s.dump(reply)), patch.object(s,'chat',return_value=s.dump(vote)):
                result=s.dispatch('/agent',dict(q=q,rev=3,ids=list(ids),project=self.row['p'],use=True))
                self.assertEqual(bool(result['items']),keep,result['rejections'])
                if not keep:
                    self.assertEqual(result['rejections'].get('object_binding'),1)

    def test_blind_approval_cannot_transfer_measurements_or_invent_inspection_results(self):
        # The reviewer always votes yes, even for incorrect answers.
        purge, cure = '定位销清洗温度为35℃。', '定位销固化温度为85℃。'
        pending = '法兰样件已递交，尚未开始审核。'
        later = '法兰提交时尚未开始审核，随后已通过审核。'
        rows = [purge, cure, pending, later, '定位销清洗温度为35.0℃，定位销固化温度为85.0℃。',
                '甲机的保压时间为12.5秒。', '法兰审批结果待确认。',
                '定位销清洗温度为31℃，定位销固化温度为31℃。', '定位销清洗温度为40℃。',
                '法兰审批尚未开始，随后审批通过。', '法兰审核未开始，阀门已通过审核。']
        s.update(dict(rev=2,rows=[dict(self.row,body='\n'.join(rows))]))
        def ask(line,question,answer,expected):
            vote=dict(verdicts=[dict(index=0,verdict='supported')],
                      coverage=[dict(part=question,indices=[0])])
            reply=dict(items=[dict(text=answer,refs=[dict(id='a',line=line)])])
            with self.subTest(line=line,answer=answer), patch.object(runtime_agent,'run_hermes',
                    return_value=s.dump(reply)),patch.object(s,'chat',return_value=s.dump(vote)) as review:
                result=s.dispatch('/agent',dict(q=question,rev=3,ids=['a'],project=self.row['p'],use=True))
                review.assert_called_once()
                self.assertEqual(result['delivery'],'answered' if expected else 'rejected')
                self.assertFalse(result['fallback'])
        q='定位销清洗温度是多少？'
        ask(1,q,purge,True)
        ask(2,q,'定位销清洗温度为85℃。',False)
        ask(2,q,'85℃',False)
        ask(5,q,'定位销清洗温度为85℃。',False)
        ask(5,q,'35°C',True)
        ask(8,q,'定位销固化温度为31℃。',False)
        ask(9,q,'40秒',False)
        ask(9,q,'４０℃',True)
        ask(9,'请问'+q,'定位销清洗温度为40℃。',True)
        ask(9,q,'清洗温度为40℃。',True)
        ask(9,q,'1234℉',False)
        ask(5,q,'定位销清洗温度为85℃，定位销固化温度为35℃。',False)
        ask(5,q,'定位销清洗温度为35℃，定位销固化温度为85℃。',True)
        ask(6,'甲机的保压时间是多少？','甲机的保压时间是12.5秒。',True)
        ask(6,'甲机的保压时间是多少？','甲机的保压时间是12.8秒。',False)
        status='法兰样件是否已通过审核？'
        ask(3,status,'法兰样件已通过审核。',False)
        ask(3,status,'法兰样件审核已通过。',False)
        ask(3,status,'法兰样件尚未开始审核。',True)
        ask(4,'法兰是否已通过审核？','法兰已通过审核。',True)
        ask(7,'法兰审批进度如何？','法兰已通过审批。',False)
        ask(10,'法兰审批进度如何？','法兰已通过审批。',True)
        ask(11,'法兰审核进度如何？','法兰已通过审核。',False)
        ask(11,'阀门审核进度如何？','阀门已通过审核。',True)
        ask(11,'法兰审核进度如何？','已通过审核。',False)

    def test_unassigned_is_a_project_not_a_wildcard(self):
        self.row = dict(self.row, p='')
        peer = dict(self.source, p='', id='peer', title='Unrelated', body='Other work')
        other = dict(peer, id='other', p='新项目')
        s.dispatch('/save', dict(rev=self.rev, rows=[self.row, peer, other]), http=True)
        self.rev += 1
        for changes in (dict(project='新项目'), dict(ids=['peer']), dict(project='新项目', ids=['other']),
                        dict(q='Other work'), dict(ids=['a', 'peer'])):
            request = self.select()
            self.assertEqual(request['project'], '')
            with self.subTest(changes=changes), patch.object(runtime_agent, 'run_hermes') as run:
                with self.assertRaises(ValueError):
                    s.dispatch('/agent', dict(request, **changes), http=True)
                run.assert_not_called()
        request = self.select()
        result = self.answer([1], [0], request=request)
        self.assertEqual(result['delivery'], 'answered')
        self.assertEqual([(r['id'], r['p']) for r in result['records']], [('a', '')])
        with self.assertRaises(ValueError):
            s.dispatch('/agent', request, http=True)

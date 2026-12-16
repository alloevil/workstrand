"""Held-out, fictional stage contrasts. No target or alias is sent to the generator."""
from dataclasses import dataclass


# These names are scoring anchors only. Other labels require a semantic review.
# English and Chinese rows are separate examples rather than literal translations.
NAMES = {
    'booking': ('会议安排|会议预约|会议计划|会议邀请|研讨会安排|会议预订|日程安排',
                'Meeting scheduled|Meeting scheduling|Meeting arrangement|Meeting booking|Meeting invitation|Workshop scheduling|Workshop booking'),
    'minutes': ('会议纪要|会议记录|会议总结|研讨会纪要|会议回顾',
                'Meeting minutes|Meeting notes|Meeting summary|Workshop minutes|Workshop notes'),
    'inspection': ('检查计划|巡检计划|检验计划|巡检安排|检查安排|检修计划|工作计划',
                   'Inspection plan|Inspection schedule|Scheduled inspection|Maintenance plan|Work plan'),
    'inspected': ('巡检记录|检查记录|检验报告|检查报告|巡检报告|检查结果',
                  'Inspection report|Inspection results|Inspection record|Inspection log'),
    'start': ('项目启动|项目启动记录|启动记录|项目立项|项目启动会',
              'Project kickoff|Project launch|Project initiation|Project start|Project kick-off'),
    'progress': ('工作进展|项目进展|进展更新|项目进度|进度更新|进度报告',
                 'Project progress|Progress update|Work progress|Project update|Status update'),
    'release': ('上线记录|发布记录|版本发布|发布说明|上线报告|版本发布记录',
                'Release notes|Deployment record|Release|Deployment|Release update'),
    'decision': ('决策记录|决策|决议|方案决策|技术决策|决策纪要',
                 'Decision record|Decision|Decision log|Decision summary|Decision review'),
    'test': ('测试报告|测试结果|测试记录|验证记录|验证报告',
             'Test report|Test results|Test record|Validation report'),
    'plan': ('工作计划|行动计划|待办事项|待办|任务计划|任务安排|工作安排',
             'Work plan|Action plan|Task plan|Planned work|To-do|Action item'),
    'test_plan': ('测试计划|测试安排|验证计划|工作计划',
                  'Test plan|Test schedule|Planned test|Validation plan|Work plan'),
    'release_plan': ('发布计划|上线计划|发布安排|工作计划',
                     'Release plan|Deployment plan|Release schedule|Planned release|Work plan'),
    'retro': ('复盘|项目复盘|经验教训|复盘记录|复盘总结|问题复盘',
              'Retrospective|Lessons learned|Postmortem|Post-mortem|Project retrospective'),
    'risk': ('风险|风险记录|风险评估|风险提示|风险预警',
             'Risk|Risk record|Risk assessment|Risk alert|Risk report'),
    'resolution': ('问题解决|问题处理|故障处理|故障解决|故障修复|修复记录|问题修复',
                   'Issue resolution|Incident resolution|Bug fix|Fix report|Incident recovery'),
    'quote': ('供应商报价|采购报价|报价记录|报价单|报价',
              'Vendor quote|Supplier quote|Quotation|Quote received|Supplier quotation'),
    'order': ('采购订单|采购下单|下单记录|采购记录|订单记录',
              'Purchase order|Order placed|Purchase record|Procurement order'),
    'handoff': ('交接记录|工作交接|移交记录|交接单|移交清单',
                'Handover|Handoff|Handover record|Shift handover|Shift handoff'),
    'done': ('完成记录|工作完成|任务完成|工作进展|工作记录|工作总结',
             'Completed work|Task completion|Work update|Progress update|Completion report'),
    'empty': ('', ''),
}

# (state A, state B, Chinese A, Chinese B, English A, English B)
PAIRS = (
    ('booking', 'minutes',
     '已发出工艺评议会邀请，定在下周四。', '工艺评议会刚散会，讨论要点已记入纪要。',
     'Reserved Tuesday afternoon for the accessibility roundtable.', 'The accessibility roundtable ended. Its minutes cover contrast and keyboard access.'),
    ('inspection', 'inspected',
     '周日将巡检西侧机房的风机。', '西侧机房风机巡检完毕，振动读数均正常。',
     'I will inspect the loading dock seals on Friday.', 'The loading dock seal inspection found two worn gaskets.'),
    ('start', 'progress',
     '今天正式启动“青石”档案迁移项目。', '“青石”档案迁移项目本周进度从四成推进到六成。',
     'The Lantern accessibility project kicked off this morning.', 'The Lantern accessibility project has reached its third milestone.'),
    ('test_plan', 'test',
     '排好了周五的兼容性测试，覆盖八种终端。', '兼容性测试结束，八种终端中有七种通过。',
     'The endurance test is scheduled for next Monday.', 'The endurance test finished with zero dropped samples.'),
    ('empty', 'decision',
     '两个备选仓库还没定用哪一个。', '评审后决定使用北仓，因为距车站更近。',
     'We have yet to decide which queue to use.', 'We chose the priority queue to reduce wait time.'),
    ('release_plan', 'release',
     '周一凌晨将发布财务插件的新版本。', '财务插件的新版本已于凌晨正式发布。',
     'The invoice service release is pencilled in for March 8.', 'The invoice service release went live on March 8.'),
    ('plan', 'done',
     '明天要核对工时汇总表。', '今天已核对完工时汇总表。',
     'I will reconcile the travel receipts tomorrow.', 'I finished reconciling the travel receipts today.'),
    ('booking', 'minutes',
     '调整了安全例会的时间，改约到明早九点。', '安全例会已经开完，会议记录写明了三处隐患。',
     'Moved our budget sync to the last slot on Thursday.', 'The budget sync ended with notes on staffing and travel.'),
    ('risk', 'resolution',
     '冷凝水有倒灌风险，可能影响值班室。', '值班室冷凝水倒灌故障已处理，排水恢复正常。',
     'The failing fan could overheat the rack.', 'A replacement fan resolved the rack overheating issue.'),
    ('quote', 'order',
     '已收到海湾供应商的密封件报价单。', '已向海湾供应商下达密封件采购订单。',
     'A supplier sent a quotation for twelve benches.', 'A purchase order for twelve benches was placed with the supplier.'),
    ('plan', 'handoff',
     '明晚要把巡检台账交给夜班。', '巡检台账已移交夜班，双方签字确认。',
     'I will hand over the routing logs at noon.', 'The next shift signed for the routing logs at handover.'),
    ('empty', 'booking',
     '是否组织售后交流会还没有定。', '已给售后交流会预订周三下午的会议室。',
     'We have not decided whether to hold a customer workshop.', 'The customer workshop is booked for the second week of May.'),
    ('progress', 'retro',
     '翻译项目已完成三章，还剩五章。', '翻译项目复盘发现，术语表建得太晚导致重复校对。',
     'The field rollout is halfway through its third region.', 'A retrospective of the field rollout found that late training caused delays.'),
    ('inspection', 'inspected',
     '消防门检查已列入明天的日程。', '消防门检查结束，二号门闭门器异常。',
     'Next shift will inspect the pump bearings.', 'The pump bearing inspection showed no visible wear.'),
    ('test_plan', 'test',
     '光照稳定性验证改在周末做。', '光照稳定性验证已完成，最大偏差为百分之一。',
     'We plan to test whether the relay survives a power cut.', 'The relay passed the power cut test on all three trials.'),
    ('release_plan', 'release',
     '已完成上线排期，库存查询功能要到周五才发布。', '库存查询功能提前到今天上线了。',
     'The rollout calendar is final, but version 8 will ship next week.', 'Version 8 shipped today, ahead of the rollout calendar.'),
    ('start', 'progress',
     '“南湖”搬迁项目今天正式立项并启动。', '“南湖”搬迁项目已经完成一半，正在推进仓库部分。',
     'We formally launched the Cedar archive project.', 'The Cedar archive project is now 72 percent complete.'),
    ('empty', 'decision',
     '此前关于更换运维平台的建议尚未批准。', '今天正式批准更换运维平台。',
     'No decision has been made about the venue change.', 'The board approved the venue change.'),
    ('booking', 'minutes',
     '原订今天的读书分享会没开，已改约下周。', '读书分享会已结束，纪要记录了两种阅读方法。',
     'The design forum did not take place today. It has been rescheduled for Monday.', 'The design forum concluded and its minutes summarize the feedback.'),
    ('risk', 'resolution',
     '发现接插件松动风险，可能造成信号中断。', '接插件松动问题已修复，信号恢复稳定。',
     'A loose sensor may interrupt the calibration line.', 'Securing the loose sensor restored the calibration line.'),
    ('quote', 'order',
     '包装箱报价已收到，目前尚未下单。', '根据此前的报价，包装箱采购订单已经发出。',
     'The vendor quoted a price for pallets. No order has been placed.', 'The order for pallets was placed against the vendor quote.'),
    ('plan', 'done',
     '已列好清单，明天逐项清点样品。', '样品已按清单逐项清点完毕。',
     'I am due to update the operations manual tomorrow.', 'I completed the operations manual update this afternoon.'),
    ('plan', 'handoff',
     '计划下班前将试验台钥匙交接给值班员。', '试验台钥匙已交接，值班员签收。',
     'Tomorrow I will transfer custody of the spare radios.', 'Custody of the spare radios was transferred and acknowledged.'),
    ('booking', 'minutes',
     '榫卯工坊的校对会安排在下周三。', '榫卯工坊的校对会已经结束，纪要记载了三处错字。',
     'The Atlas review has been booked for Friday.', 'The Atlas review concluded with minutes covering the drawing changes.'),
    ('test_plan', 'test',
     '赤湾的隔音测试定于下周一，尚未进行。', '赤湾的隔音测试结束，噪声降低了三分贝。',
     'The Grove vibration test will take place next Friday.', 'The Grove vibration test ended with all readings within limits.'),
)


@dataclass(frozen=True)
class Case:
    key: str
    draft: str
    state: str
    aliases: tuple
    language: str
    project: str = ''
    past: str = ''
    preferred: str = ''


# The same corrected template must be used for one stage and avoided for the other.
HISTORY = {
    (24, 'zh'): ('榫卯工坊', '榫卯工坊校对会已结束，已记录结论。', '工坊议事簿'),
    (24, 'en'): ('Atlas', 'Atlas review ended. We captured the minutes.', 'Atlas debrief log'),
    (25, 'zh'): ('赤湾', '赤湾的隔音测试已排在周二。', '声学验证排期'),
    (25, 'en'): ('Grove', 'Grove vibration testing is scheduled for May.', 'Grove test calendar'),
}


def cases():
    for number, (left, right, *texts) in enumerate(PAIRS, 1):
        for index, text in enumerate(texts):
            lang = 'zh' if index < 2 else 'en'
            side = index % 2
            state = (left, right)[side]
            project, past, preferred = HISTORY.get((number, lang), ('', '', ''))
            pinned = preferred and ((number == 24 and side == 1) or (number == 25 and side == 0))
            aliases = (preferred,) if pinned else tuple(NAMES[state][index//2].split('|'))
            yield Case(f'{lang}-{number:02d}-{"ab"[side]}', text, state, aliases, lang, project, past, preferred)

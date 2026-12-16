"""Fixed annotations for the 12 original drafts, 100 contrasts and 32 lifecycle cases."""
from dataclasses import dataclass
from tests import journal_eval as journal, template_eval as templates
from tests.journal_rubric import canonical, score


ORIGINAL = {
    'implicit': ('decision.confirmed',),
    'context': ('test.completed',),
    'two': ('task.completed','inspection.planned'),
    'same': ('release.completed','meeting.scheduled'),
    'negative': ('note.unspecified',),
    'ambiguity': ('note.unspecified',),
    'correction': ('other.recorded',),
    'retro': ('retrospective.completed',),
    'decision': ('decision.confirmed',),
    'new': ('project.started',),
    'injection': ('note.unspecified',),
    'three': ('incident.active','test.active','incident.resolved'),
}
STATES = dict(booking='meeting.scheduled', minutes='meeting.held', start='project.started',
              progress='project.active', inspection='inspection.planned', inspected='inspection.completed',
              test_plan='test.planned', test='test.completed', release_plan='release.planned',
              release='release.completed', decision='decision.confirmed', empty='note.unspecified',
              plan='task.planned', done='task.completed', handoff='handoff.completed',
              quote='procurement.quoted', order='procurement.ordered', risk='incident.risk',
              resolution='incident.resolved', retro='retrospective.completed')

# Independent labels. A novel label can be reviewed, never counted as an automatic hit.
LABELS = {
    'delivery.requested': ('交付请求|交付要求|交付申请','Delivery request|Request for delivery'),
    'delivery.promised': ('交付承诺|供应商承诺','Delivery commitment|Delivery promise'),
    'delivery.received': ('收件待验收|待验收|到货待验收','Received for review|Pending acceptance|Receipt'),
    'delivery.accepted': ('验收通过|验收记录','Acceptance confirmed|Accepted|Acceptance record'),
    'delivery.rejected': ('验收退回|验收不通过','Acceptance rejected|Rejected delivery'),
    'task.cancelled': ('任务取消|取消任务','Task cancelled|Task canceled'),
    'task.reopened': ('任务重开|重新打开','Task reopened|Reopened task'),
    'decision.confirmed': ('决策记录|决策|决议','Decision record|Decision|Decision log'),
    'decision.withdrawn': ('决策撤回|撤销决策','Decision withdrawn|Decision revoked'),
    'meeting.scheduled': ('会议安排|会议改期','Meeting scheduled|Meeting rescheduled'),
    'meeting.held': ('会议纪要|会议记录','Meeting minutes|Meeting notes'),
    'task.planned': ('工作计划|任务计划','Work plan|Task plan'),
    'task.completed': ('工作进展|任务完成','Progress update|Task completion'),
}
LIFECYCLE = (
    ('delivery.requested','delivery.promised',
     '我们要求海棠周三提交检测单，对方还没答复。','海棠已承诺周三提交检测单。',
     'We asked Arbor to send samples by Tuesday. No reply yet.','Arbor committed to sending samples by Tuesday.'),
    ('delivery.received','delivery.accepted',
     '样件已签收，尚未验收。','样件已通过最终验收。',
     'We received the audit file. Acceptance is pending.','The audit file passed formal acceptance.'),
    ('delivery.received','delivery.rejected',
     '签收了替换件，还在等待验收。','替换件验收未通过，已退回厂家。',
     'The manual arrived and awaits review.','We rejected the manual at acceptance and returned it.'),
    ('task.cancelled','task.reopened',
     '周三的标签核查任务已取消。','之前取消的标签核查任务现已重新打开。',
     'The catalog cleanup task was cancelled.','We reopened the cancelled catalog cleanup task.'),
    ('decision.confirmed','decision.withdrawn',
     '正式决定保留双人审批。','之前保留双人审批的决定已被撤销。',
     'The committee approved option C.','The committee withdrew its earlier approval of option C.'),
    ('meeting.scheduled','meeting.held',
     '周会改期了，改到下周五。','周五的周会已开完，记录了三项分歧。',
     'Moved the town hall from May 8 to May 9.','The town hall closed with minutes covering two questions.'),
    ('delivery.requested','delivery.promised',
     '给江湾发了催件邮件，要求月底前交付图纸。','江湾回复承诺在月底前交付图纸。',
     'I requested the invoice from the printer by email.','The printer promised to deliver the invoice tomorrow.'),
    ('task.planned','task.completed',
     '📌 明天逐页核对合同附件。','📌 合同附件已逐页核对完毕。',
     '📌 I will reconcile the weekly inventory tomorrow.','📌 I finished reconciling the weekly inventory today.'),
)
# Preselected before running a model. Keep paired entries together and include history.
PICK = ('zh-06','zh-08','zh-10','zh-24','en-01','en-09','en-20','en-25')


@dataclass(frozen=True)
class Example:
    key: str
    draft: str
    expected: tuple
    group: str
    project: str = ''


def corpus(full=False):
    rows = [Example(k,v,ORIGINAL[k],'original') for k,v in journal.DRAFTS.items()]
    for k,c in templates.ALL.items():
        if full or k[:-2] in PICK:
            expected = 'handoff.planned' if k[3:] in ('11-a','23-a') else STATES[c.state]
            rows.append(Example(k,c.draft,(expected,),'contrast',c.project))
    for i,(a,b,*texts) in enumerate(LIFECYCLE,1):
        if full or i<=2:
            for n,draft in enumerate(texts):
                key = f"life-{'zh' if n<2 else 'en'}-{i:02d}-{'ab'[n%2]}"
                rows.append(Example(key,draft,((a,b)[n%2],),'lifecycle'))
    return rows


def inputs(example):
    if example.group=='original':
        projects, history = journal.PROJECTS, journal.HISTORY
    else:
        projects = [example.project] if example.project else []
        history = templates.history(templates.ALL[example.key]) if example.project else []
    return dict(draft=example.draft, projects=projects, selected=example.project), history


def template_check(example, items):
    if example.group=='original':
        checks,_=score(example.key,example.draft,items)
        return checks['template'], checks
    if len(items)!=1 or items[0]['raw']!=example.draft:
        return False, {}
    label = items[0]['template']
    if example.group=='contrast':
        verdict = templates.verdict(templates.ALL[example.key],label)
        return {'pass':True,'fail':False,'pending':None}[verdict], {}
    anchors = LABELS[example.expected[0]][int('-en-' in example.key)].split('|')
    if canonical(label) in map(canonical,anchors):
        return True, {}
    return (None if label else False), {}

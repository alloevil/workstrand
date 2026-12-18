"""Record-bound claim frames. Only trusted Workstrand projections supply values."""
from datetime import date

from .events import work_id
from .grounding import units
from .memory_engine import digest, wire

RULES = """
优先用结构化声明替代可核对的结论。每项只能选一种格式，frame 项禁止 text 和额外字段。
例如 {"frame":{"op":"work","state":"received"},"refs":[{"id":"来源id","quote":"workStates 中的完整键"}]}。
work 只引用一个 workStates 条目，state 必须逐字一致。closed 只引用 closed 列表中的原句且没有 workStates。
decision 只引用 decisionStates 标为 confirmed 的原句。before 按记录日期先后引用同一项目的两条不同记录，各引用完整一行，不能推断因果。
closed、decision、before 的 frame 只有 op。无对应记录时不要编造。其他自由结论沿用 text 和 refs。
"""

STATES = {
    'open': ('待处理', 'open'), 'started': ('已开始', 'started'),
    'completed': ('已完成', 'completed'), 'cancelled': ('已取消', 'cancelled'),
    'resolved': ('已解除', 'resolved'), 'reopened': ('已重开', 'reopened'),
    'returned': ('已退回', 'returned'), 'corrected': ('撤销完成', 'completion reversed'),
    'received': ('已签收，待验收', 'received, pending acceptance'),
    'accepted': ('验收通过', 'accepted'), 'rejected': ('验收退回', 'rejected'),
    'rescheduled': ('已改期', 'rescheduled'), 'followed': ('已催办', 'followed up'),
    'resumed': ('已恢复推进', 'resumed'),
}


def day(value):
    try:
        return isinstance(value, str) and len(value) == 10 and date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def render(item, records, lang):
    """Fail closed on unknown grammar, ambiguous citations or unsupported relations."""
    frame, refs = item.get('frame'), item.get('refs')
    if set(item) != {'frame','refs'} or not isinstance(frame, dict) or not isinstance(refs, list):
        return None
    op = frame.get('op')
    if (op not in ('work','closed','decision','before')
            or set(frame) != ({'op','state'} if op == 'work' else {'op'})
            or len(refs) != (2 if op == 'before' else 1)):
        return None
    en = int(not (lang or 'zh').startswith('zh'))
    sources, labels = [], []
    for ref in refs:
        if not isinstance(ref, dict) or set(ref) != {'id','quote'}:
            return None
        key, quote = ref['id'], ref['quote']
        if (not isinstance(key, str) or not key or not isinstance(quote, str)
                or not quote.strip() or len(quote) > 500 or '[excluded]' in quote):
            return None
        matches = [r for r in records if r['id'] == key]
        if len(matches) != 1:
            return None
        row = matches[0]
        project = row.get('p')
        if not project or not day(row.get('day')):
            return None
        title, body = row['title'], row['body']
        # A full source sentence may include punctuation absent from the work
        # key. Resolve only a literal, unique citation and keep a canonical proof.
        if op == 'work' and quote not in row.get('workStates', {}):
            canonical = quote.rstrip('。.！!')
            if (quote not in (title, body) or canonical not in row.get('workStates', {})
                    or title.count(quote)+body.count(quote) != 1):
                return None
            quote = canonical
            refs = [dict(id=key, quote=quote)]
        if title.count(quote) + body.count(quote) != 1:
            return None
        field = 'title' if quote in title else 'body'
        src = row[field]
        if op == 'before' and quote not in src.splitlines():
            return None
        start = src.index(quote)
        if src.find(quote, start+1) >= 0:
            return None
        start = units(src[:start])
        # Per-request reading hints are not part of the original journal proof.
        # Source integrity is over the original record. Search ranks and envelope
        # hints can change between lookup and expansion on the same revision.
        hints = {'journalFields','citation','effectiveFacts','replaces','brokenLink','ranks','aliasBasis','sourceVersion'}
        evidence = {k:v for k,v in row.items() if k not in hints and (k!='truncated' or v)}
        sources.append(dict(id=key, project=project, day=row['day'], field=field,
                            span=[start,start+units(quote)], digest=digest(evidence)))
        labels.append(f"{wire(project)} · {row['day']} · #{wire(key)} · {wire(quote)}")
    label = labels[0]
    if op == 'before':
        a, b = sources
        if a['id'] == b['id'] or a['project'] != b['project'] or a['day'] >= b['day']:
            return None
        text = label + (' 的记录日期早于 ', ' was recorded before ')[en] + labels[1]
    elif op == 'decision':
        if row.get('decisionStates', {}).get(quote) != 'confirmed':
            return None
        text = label + (' · 决策已人工确认', ' · decision confirmed by user')[en]
    elif op == 'closed':
        if quote not in row.get('closed', []) or quote in row.get('workStates', {}):
            return None
        text = label + (' · 已勾选完成', ' · marked complete')[en]
    else:
        work = row.get('workStates', {}).get(quote)
        state = frame['state']
        if (not isinstance(state, str) or state not in STATES or not work
                or state != work['state'] or not day(work['day']) or work['day'] < row['day']
                or not work['note'] or work['workId'] not in (work_id(row,'todo',quote),work_id(row,'risk',quote))):
            return None
        text = label + (' · 范围内状态 ', ' · status in scope ')[en] + STATES[state][en]
        text += f" ({work['day']} · #{wire(work['note'])})"
        if work.get('when'):
            if not day(work['when']):
                return None
            text += (' · 期限 ', ' · due ')[en] + work['when']
        sources[0]['workId'] = work['workId']
    proof = dict(version=1, frame=frame, sources=sources, language='en' if en else 'zh')
    return dict(text=text, refs=refs, proof=proof)


def matches(item, records, lang):
    """Rebuild a cached claim from the exact input batch, including the rendered text."""
    proof = item.get('proof')
    if not isinstance(proof, dict):
        return False
    rebuilt = render(dict(frame=proof.get('frame'), refs=item.get('refs')), records, lang)
    return wire(item) == wire(rebuilt)

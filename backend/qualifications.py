"""Source-local scope for automated assertions.

A comma can separate a condition from its consequence. Keep those together
until a sentence boundary. Never infer that a prerequisite was fulfilled.
"""
import re

from . import events

# Keep decimal points and soft line wraps. An exclusion is an absolute
# evidence boundary, even if text on either side looks related.
_BOUNDARY = re.compile(r'[。；;！？!?]|[，,](?=另(?:外|一方面|决定|确认|安排))|\.(?=\s|$|[\u3400-\u9fff])|(?<![，,])\r?\n|\[excluded\]')
_EXTRA = re.compile(r'(?:^|[，,：:\s])若|只要|只有.{1,96}才|(?<!例)如(?:获|经|能|需|签|未|无|有)|'
                    r'须待|待.{1,48}(?:后|方可)|以.{1,60}为前提|要是|取决于|\b(?:contingent on|subject to|assuming that)\b', re.I)


_PROVISO = re.compile(r'^(?:以上|上述|该|此)(?:项|个)?(?:安排|决定|决议|计划|指派).{0,6}(?:须|需|取决于)')


# A follow-up that explicitly retracts the preceding decision. Do not
# invalidate the previous assertion for a different named cancellation.
_RETRACT = re.compile(
    r'(?:^|[，,：:]\s*)(?:随后|后来|现已|现|已|但)?(?:被)?'
    r'(?:(?:撤销|撤回|取消|作废)(?:(?:该|此|上述|这一|原)(?:项|个)?(?:安排|决定|计划|决议|指派))?|'
    r'(?:(?:该|此|本|上述|这一|原)(?:项|个)?)?(?:决定|安排|计划|决议|指派)(?:已|现已|现予)?(?:被)?(?:撤销|撤回|取消|作废)|'
    r'(?:(?:负责人|日期|时间|承诺|安排|计划)(?:[、和及](?:负责人|日期|时间|承诺|安排|计划))*|上述内容|以上安排)'
    r'(?:均|都)?不再有效)(?=[，,\s]|$)|'
    r'^(?:(?:this|that|the above) (?:decision|plan|assignment)|it) (?:has been|is|was) '
    r'(?:cancelled|canceled|withdrawn|revoked)\b|'
    r'\b(?:has|have|had) (?:since |now )?(?:cancelled|canceled|withdrawn|revoked) '
    r'(?:this|that|the above) (?:decision|plan|assignment)\b', re.I)


def conditional(text):
    # A calendar token cannot terminate a waiting clause. In particular,
    # the first half of a relative day must not bind to an earlier 等.
    cue = text.strip().replace('后天','__')
    return bool(events.conditional.search(cue) or _EXTRA.search(cue))


def disclaimed(title):
    # A short draft or invalidation heading constrains the note below.
    return bool(len(title)<=100 and re.search(
        r'备选|草案|候选方案|未获(?:批|准)|已撤[销回]|已作废|(?:安排|调整|改派|通知)作废|'
        r'\b(?:draft|withdrawn|revoked)\b', title, re.I))


def sentences(text):
    return [part.strip() for part in _BOUNDARY.split(text) if part.strip()]


def _ranges(text):
    start = 0
    for end in _BOUNDARY.finditer(text):
        if text[start:end.start()].strip():
            yield start, end.start()
        if end.group() == '[excluded]':
            yield None
        start = end.end()
    if text[start:].strip():
        yield start, len(text)


def constraints(text):
    """Half-open ranges in the visible source. Never cross a redaction."""
    conditions, withdrawn = [], []
    prev = None
    for span in _ranges(text):
        if span:
            sentence = text[span[0]:span[1]].strip()
            if prev and _PROVISO.search(sentence):
                conditions.extend((prev, span))
            elif conditional(sentence):
                conditions.append(span)
            elif _RETRACT.search(sentence):
                if prev:
                    withdrawn.append(prev)
                withdrawn.append(span)
        prev = span
    return conditions, withdrawn


def has_retraction(text):
    return any(_RETRACT.search(s) for s in sentences(text))


def touches(text, quote, spans):
    if not quote or not spans:
        return False
    pos = text.find(quote)
    for start, end in spans:
        if pos < 0:
            break
        if pos + len(quote) <= start:
            pos = text.find(quote, start-len(quote)+1)
        if 0 <= pos < end:
            return True
    return False


def filter_extraction(record, knowledge):
    """Filter model output only. Preserve independent facts, risks and names."""
    conditions, withdrawn = constraints(record)
    title, sep, body = record.partition('\n')
    if sep and body and disclaimed(title):
        withdrawn.append((len(title)+1,len(record)))
    spans = sorted(conditions + withdrawn)
    if not spans:
        return
    for key in ('decision', 'todo'):
        if knowledge.get(key):
            knowledge[key] = [q for q in knowledge[key] if not touches(record, q, spans)]
    if knowledge.get('taskUpdates'):
        changes = [u for u in knowledge['taskUpdates'] if not touches(record, u['quote'], spans)]
        if changes:
            knowledge['taskUpdates'] = changes
        else:
            del knowledge['taskUpdates']
    summary = knowledge.get('summary')
    if summary and (summary not in record or
                    touches(record, summary, conditions) and not conditional(summary) or
                    touches(record, summary, withdrawn) and not has_retraction(summary)):
        # An abstractive summary can silently strip the premise. Keep a
        # complete source sentence, never truncate it immediately before "if".
        knowledge['summary'] = (record.strip() if len(record.strip())<=450 else
                                next((s for s in sentences(record) if len(s)<=450
                                      and not touches(record, s, spans)), ''))


def drops_context(item, records):
    """Use the claim's own span when quoted along with unrelated context."""
    claim = item['text'].strip().rstrip('。.')
    for ref in item['refs']:
        quote = ref['quote']
        row = records.get(ref['id'], {})
        if quote in row.get('body','') and disclaimed(row.get('title','')):
            return True
        for value in (row.get('title',''), row.get('body','')):
            if quote not in value:
                continue
            conditions, withdrawn = constraints(value)
            target = claim if claim and claim in quote else quote
            if touches(value, target, withdrawn) and not has_retraction(claim):
                return True
            if touches(value, target, conditions) and not (claim in quote and constraints(claim)[0]):
                return True
    return False


def restore_literal(draft, records):
    """For an otherwise empty automatic page, review the intact source.

    Only expand a solitary clipped literal in a short visible field. Never
    rewrite a synthesis, add sources or bypass the ordinary verdict.
    """
    if len(draft['items']) != 1 or draft['omitted']:
        return
    item, = draft['items']
    if 'proof' in item or len(item['refs']) != 1:
        return
    ref, = item['refs']
    excerpt = item['text'].strip().rstrip('。.')
    if not excerpt or excerpt not in ref['quote'] or not drops_context(item, records):
        return
    row = records[ref['id']]
    fields = [v.strip() for v in (row['title'], row['body']) if ref['quote'] in v]
    if len(fields) != 1 or row.get('truncated'):
        return
    original, = fields
    if len(original) <= 450 and '[excluded]' not in original and len(sentences(original)) <= 2:
        item['text'] = ref['quote'] = original

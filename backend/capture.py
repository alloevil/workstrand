"""Extract verbatim evidence using the same policy as the offline editor."""
import json
from pathlib import Path
import re
from . import events

_policy = json.loads(Path(__file__).with_name('capture.json').read_text(encoding='utf-8'))
def _compile(spec):
    return {key: re.compile(pattern, re.I) for key, pattern in spec.items()}

_patterns = _compile({k: v for k, v in _policy.items() if isinstance(v, str)})
_labels = _compile(_policy['labels'])
_signals = _compile(_policy['signals'])
_work_cues = [group[k] for group in (_labels, _signals) for k in ('todo', 'risk')]


def _kind(patterns, text):
    return next((k for k, pattern in patterns.items() if pattern.search(text)), '')


def _work_candidate(text):
    return events.may_change_projection(text) or any(p.search(text) for p in _work_cues)


def projection_evidence(row, updates):
    """Only work states and event statuses are consumed by memory_engine.projected.

    Skip full extraction for plain text with no possible transition or target.
    Keep the row in replay for aliases, ordering and links. Never reuse a result
    from a different scope, redaction, date or version.
    """
    if (row.get('taskMode') == 'legacy' or row.get('captureMode') == 'semantic'
            or any(row.get(k) for k in ('knowledge', 'taskAction', 'interpretation',
                                        'corrections', 'decisions', 'closed'))):
        return evidence(row, updates)
    for raw in (row['title'] + '\n' + row['body']).splitlines():
        for sentence in map(str.strip, _patterns['sentence'].split(raw)):
            if not sentence:
                continue
            if _work_candidate(sentence):
                return evidence(row, updates)
            parts = _patterns['clause'].split(sentence)
            if len(parts) > 1 and any(_work_candidate(part.strip()) for part in parts):
                return evidence(row, updates)
    return ()


def evidence(row, updates=None):
    """Yield (quote, type, origin). An ignored quote remains available for correction."""
    corrections = {c['text']: c['kind'] for c in row.get('corrections') or []}
    reviewed = {r['quote'] for r in row.get('decisions') or []}
    locked = set(corrections) | reviewed | set(row.get('closed') or [])
    ai = row.get('knowledge') or {}
    model = [(q.strip(), kind) for kind in _labels if isinstance(ai, dict) and isinstance(ai.get(kind), list)
             for q in ai[kind][:20] if isinstance(q, str) and q.strip()]
    if row.get('captureMode') == 'semantic':
        content = row['title']+'\n'+row['body']
        facts = {} if row.get('organised') else {q:(k,'model') for q,k in model}
        for f in (row.get('organised') or {}).get('facts',[]):
            facts[f['quote']] = (f['kind'],'model')
        delivery = events.delivery_event(row)
        if delivery:
            # A delivery tracks the external party. Never duplicate it as a personal task.
            facts = {q:v for q,v in facts.items() if v[0] != 'todo'}
            if events.flow(delivery):
                facts[delivery] = ('todo','model')
            elif updates is not None:
                updates[delivery] = events.parse(delivery)
        for q in map(str.strip,content.splitlines()):
            kind = _kind(_labels,q)
            if kind and ''.join(re.split('[:：]',q)[1:]).strip():
                facts[q] = (kind,'user')
            if events.confirmed_flow(row,q):
                facts[q] = ('todo','user')
        facts.update({q:('decision','user') for q in reviewed})
        facts.update({q:(k,'user') for q,k in corrections.items()})
        facts = {q:v for q,v in facts.items() if q and q in content}
        for q,(kind,source) in facts.items():
            if kind and not any((q in other or other in q) and (
                origin=='user' and source=='model' or origin==source and len(other)>len(q))
                for other,(_,origin) in facts.items()):
                yield q,kind,source
        return
    heading = events.qualifier(row['title'])
    content = row['title'] + '\n' + row['body']
    context = 'context' if events.caveat.search(content) else next((
        reason for s in map(str.strip, _patterns['sentence'].split(content))
        if s and (reason := events.qualifier(s)) and not events.correction(s) and not events.parse(s)), None)
    for i, raw in enumerate(content.splitlines()):
        if _patterns['relation'].match(raw.strip()):
            yield raw.strip(), 'relation', 'rule'
            continue
        for sentence in _patterns['sentence'].split(raw):
            sentence = sentence.strip()
            if not sentence:
                continue
            # Preserve previously reviewed, corrected or completed sentence keys.
            reason = events.qualification(sentence, context or (heading if i else None))
            parsed = ('unverified', '', '', '', reason) if reason else events.parse(sentence)
            units = [sentence] if (
                sentence in locked or events.confirmed_flow(row, sentence) or reason or events.correction(sentence) or events.conditional.search(sentence)
                or (parsed or ('',))[0] == 'returned'
                or _kind(_labels, sentence) or sentence.endswith(('?', '？'))
            ) else _patterns['clause'].split(sentence)
            for part in units:
                text = part.strip()
                if not text:
                    continue
                if text in corrections:
                    yield text, corrections[text], 'user'
                elif text not in locked and not _patterns['relation'].match(text) and (
                        update := parsed if text == sentence else events.parse(text)):
                    if updates is not None:
                        updates[text] = update
                elif events.confirmed_flow(row, text):
                    yield text, 'todo', 'user'
                elif text not in locked and events.flow(text):
                    yield text, 'todo', 'rule'
                elif _patterns['exclude'].search(text):
                    yield text, '', 'rule'
                elif text in reviewed:
                    yield text, 'decision', 'user'
                elif text in locked:
                    yield text, 'todo', 'user'
                elif _patterns['relation'].match(text):
                    yield text, 'relation', 'rule'
                elif _kind(_labels, text):
                    yield text, _kind(_labels, text), 'rule'
                else:
                    kind = _kind(_signals, text)
                    if kind:
                        yield text, kind, 'rule'
                    else:
                        spans = {q: 'user' for q in sorted(locked) if q and q in text}
                        for q, suggestion in model:
                            if len(q) < 2 or q not in text or q in locked:
                                continue
                            spans[q] = suggestion if spans.get(q, suggestion) == suggestion else ''
                        for q, suggestion in spans.items():
                            if suggestion == 'user':
                                yield q, corrections.get(q, 'decision' if q in reviewed else 'todo'), 'user'
                            elif suggestion and not any(
                                    s != q and text.index(q) < text.index(s) + len(s)
                                    and text.index(s) < text.index(q) + len(q) for s in spans):
                                yield q, suggestion, 'model'

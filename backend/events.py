"""Replay exact, source-backed work updates within one scoped project."""
from collections import defaultdict
from datetime import date, timedelta
from itertools import groupby
from pathlib import Path
import json
import re

spec = json.loads(Path(__file__).with_name('capture.json').read_text('utf-8'))['events']


def _compile(pattern):
    return re.compile(pattern.replace('<date>', spec['date']).replace('<verb>', spec['verb'])
                      .replace('<past>', '|'.join(spec['past'])), re.I)


_flows = [(mode, _compile(pattern), order.split('-')) for mode, pattern, order in spec['flow']]


def flow(text):
    if len(text) > 240 or conditional.search(text) or qualifier(text) or text.endswith(('?', '？')):
        return None
    plain = re.sub(r'^#[^\s，,。]+\s+', '', text).rstrip('。.！!').strip()
    for mode, pattern, order in _flows:
        match = pattern.match(plain)
        if match:
            value = dict(zip(order, (v.strip() for v in match.groups())))
            if not all(value.values()) or value.get('actor', '').lower() in ('我', '我们', 'i', 'we'):
                return None
            return dict(mode=mode, **value)
    return None


_receipt_correction = _compile(spec['receiptCorrection'])
_corrections = [_compile(spec[k]) for k in ('correction', 'retraction')]
caveat = _compile(spec['caveat'])
conditional = _compile(spec['conditional'])
_guard = _compile(spec['guard'])
_qualifiers = [(kind, _compile(pattern)) for kind, pattern in spec['qualification'].items()]
_followup, _cause = _compile(spec['followup']), _compile(spec['cause'])
_change_cue = _compile(spec['changeCue'])
_rules = [(kind, _compile(expr), order.split('-')) for kind, expr, order in spec['rules']]
_prefix, _lead, _article = (_compile(spec[name]) for name in ('prefix', 'lead', 'article'))
_before = _compile(r'^<date>(?:之前|前)?\s*')
_after = _compile(r'\s+(?:(?:by|on) )?<date>$')
_action = _compile(r'^(<verb>)(?![a-z])\s*(?:的)?(.{2,80})$')
_date = _compile('<date>')


def _clean(text):
    return _prefix.sub('', text.strip().lower().rstrip('。.！!')).strip()


def _subject(text, verb='', risk=False):
    obj = _clean(text)
    if risk:
        return obj, ''
    obj = _after.sub('', _before.sub('', _lead.sub('', obj))).strip()
    if verb in ('completed', '完成'):
        verb = ''
    action = _action.match(obj)
    if action and not verb:
        verb, obj = action.groups()
    verb = spec['past'].get(verb, verb)
    return _article.sub('', obj).strip(), '' if verb in ('completed', '完成') else verb


def qualifier(text):
    return next((kind for kind, pattern in _qualifiers if pattern.search(text)), None)


def correction(text):
    if match := _receipt_correction.match(_clean(text)):
        return 'rejected', (match[1] or match[2]).strip(), '', ''
    for rule in _corrections:
        m = rule.match(_clean(text))
        if m:
            return ('corrected', *_subject(m[1], m[2]), '')


def qualification(text, heading=None):
    if not heading and correction(text):
        return None
    if (not heading and any(expr.match(_clean(text)) for kind, expr, _ in _rules if kind in ('returned','missing')) and not qualifier(text)
            and not _guard.search(text) and not conditional.search(text)):
        return None
    if not _change_cue.search(text) or conditional.search(text):
        return None
    reason = qualifier(text) or heading
    if reason:
        return reason
    if _guard.search(text):
        return 'context'
    chunks = [s.strip() for s in re.split('[，,]', text)]
    if len(chunks) > 1 and not all((_followup if i else _cause).match(s) or parse(s)
                                   for i, s in enumerate(chunks)):
        return 'context'
    return None


def parse(text):
    if not text or text.endswith(('?', '？')):
        return None
    if len(text) > 240:
        return None
    if conditional.search(text):
        return ('conditional', '', '', '')
    if corrected := correction(text):
        return corrected
    if _guard.search(text):
        return None
    normalized = _clean(text)
    for kind, pattern, order in _rules:
        match = pattern.match(normalized)
        if match:
            parts = dict(zip(order, match.groups()))
            if 'actor' in parts:
                return kind, parts['object'].strip(), '@' + parts['actor'].strip(), parts.get('date', '')
            if kind == 'missing':
                return kind, parts['object'].strip(), '', ''
            if kind == 'resumed':
                return kind, parts['object'].strip(), '@resume', ''
            name = parts['shortage'] + '不足' if 'shortage' in parts else parts['object']
            obj, verb = _subject(name, parts.get('verb') or '', kind in ('resolved', 'supplied'))
            return kind, obj, verb, parts.get('date', '')
    return None


def _due(text, day):
    match = _date.search(text.lower())
    if not match:
        return ''
    token = match.group()
    try:
        if token[0].isdigit():
            return date.fromisoformat(token).isoformat()
        start = date.fromisoformat(day)
        offset = {'today': 0, '今天': 0, 'tomorrow': 1, '明天': 1, '后天': 2}.get(token)
        if offset is None:
            target = ('monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday')
            weekday = (min(6, '一二三四五六日天'.index(token[-1])) if '周' in token
                       else target.index(token.split()[-1]))
            offset = weekday - start.weekday()
            if token.startswith(('下', 'next ')) or (offset < 0 and not token.startswith(('本', '这', 'this '))):
                offset += 7
        return (start + timedelta(days=offset)).isoformat()
    except (ValueError, OverflowError):
        return ''


def work_id(x, kind, quote):
    code = 14695981039346656037
    for char in quote:
        code = ((code ^ ord(char)) * 1099511628211) & 0xffffffffffffffff
    return f"{x['id']}:{kind}:{code:016x}"


def effective(x, day):
    if not x.get('checks'):
        return x
    closed = set(x.get('closed') or [])
    for check in reversed(x['checks']):
        if check['day'] > day:
            (closed.discard if check['done'] else closed.add)(check['quote'])
    return dict(x, closed=sorted(closed))


def replay(scoped, evidence, ref):
    """Use the same conservative transitions as src/events.js. Never modify the input."""
    index, suffix = defaultdict(list), defaultdict(list)
    states, facts, events = {}, {}, []
    def instant(x):
        return x['day'], x.get('time') or '00:00', x.get('createdAt') or ''

    revives = ('reopened', 'corrected', 'returned')
    pending, contenders = [], defaultdict(list)
    dependencies = defaultdict(list)
    conditions, activations = [], defaultdict(list)

    def flush():
        for group in contenders.values():
            if len({(kind, when) for _, kind, when in group}) > 1:
                for event, *_ in group:
                    event['status'] = 'conflict'
        for event, target, quote, manual, when, kind, x, item in pending:
            if event['status'] == 'conflict':
                continue
            if item.get('flow', {}).get('actor') and not manual:
                inspecting = item.get('state') == 'received'
                decision = kind in ('accepted', 'rejected')
                if kind != 'cancelled' and inspecting != decision:
                    event['status'] = 'conflict'
                    continue
            if (manual or item['done'] != (kind in revives)
                    or kind in ('corrected', 'returned') and item.get('state') != 'completed'):
                disputed = (kind in revives and manual or item['done'] and kind in ('completed', 'cancelled')
                            and item.get('state') and item['state'] != kind)
                event['status'] = 'conflict' if disputed else 'blocked'
                continue
            event['status'] = 'applied'
            previous = '' if item.get('state') in ('reopened', 'returned') else item.get('when') or _due(quote, target['day'])
            if kind in ('reopened', 'returned'):
                item.pop('when', None)
            if when:
                event['before'] = previous
                event['when'] = item['when'] = when
            if kind == 'completed':
                deadline = previous
                if deadline:
                    event['daysEarly'] = (date.fromisoformat(deadline) - date.fromisoformat(x['day'])).days
            if kind in ('received', 'rejected'):
                item.pop('when', None)
            if kind in ('received', 'rejected', 'rescheduled'):
                item.pop('followed', None)
            if kind in ('received', 'rejected'):
                item['flow'].pop('date', None)
            if kind == 'rescheduled' and item.get('flow', {}).get('actor'):
                item['flow'].update(mode='promise', date=when)
            if kind not in ('followed', 'rescheduled', 'received', 'rejected'):
                item.pop('flow', None)
                item.pop('ready', None)
            if kind == 'followed':
                item['followed'] = x['day']
            item.update(done=kind not in revives and kind not in ('rescheduled', 'followed', 'resumed', 'received', 'rejected', 'started'),
                        state=kind, update=event['source'])
        contenders.clear()
        pending.clear()

    ordered = sorted(scoped, key=lambda row: (instant(row), row['id']))
    for _, batch in groupby(ordered, key=instant):
        inputs = []
        for x in batch:
            updates = {}
            facts[x['id']] = []
            for quote, kind, origin in dict.fromkeys(evidence(x, updates)):
                track = flow(quote) if kind == 'todo' else None
                if (track and track['mode'] == 'promise' and origin == 'rule' and x.get('p')
                        and quote not in (x.get('closed') or []) and quote not in (x.get('ignoredEvents') or [])
                        and _due(track['date'], x['day'])):
                    obj, verb = track['topic'].lower(), '@' + track['actor'].lower()
                    matches = [c for c in index[False, obj] if c[2] == verb and c[4].get('flow', {}).get('actor')
                               and not c[4]['done'] and c[4].get('state') != 'received'
                               and (not x.get('parent') or x['parent'] == c[0]['id'])]
                    if len(matches) == 1 and instant(matches[0][0]) != instant(x):
                        updates[quote] = ('rescheduled', obj, verb, track['date'])
                        continue
                facts[x['id']].append((quote, kind, origin))
                if kind not in ('todo', 'risk'):
                    continue
                risk = kind == 'risk'
                obj, verb = _subject(quote, risk=risk)
                manual = quote in (x.get('closed') or []) and not risk
                item = dict(done=manual, workId=work_id(x, kind, quote))
                if track:
                    obj = track['topic'].lower()
                    verb = '@' + track.get('actor', 'resume').lower()
                    item['flow'] = track
                    if track.get('date') and (due := _due(track['date'], x['day'])):
                        item['when'] = due
                states[x['id'], quote] = item
                if len(obj) >= 2:
                    entry = (x, quote, verb, manual, item, obj)
                    index[risk, obj].append(entry)
                    if track and track.get('dependency'):
                        dependencies[track['dependency'].lower()].append(entry)
                    suffix[risk, obj[-2:]].append(entry)
            link = x.get('activation')
            items = facts[x['id']]
            if (isinstance(link, dict) and x.get('parent') and x.get('p') and not x.get('versions')
                    and len(items) == 1 and items[0][:2] == (x['title'], 'todo')
                    and all(type(link.get(k)) is int for k in ('version', 'offset', 'length'))):
                key = (x['parent'], x['p'], bool(x.get('demo')), link['version'], link['offset'], link['length'])
                activations[key].append(x)
            inputs.append((x, updates))

        for x, updates in inputs:
            for text, (kind, obj, verb, token, *reason) in updates.items():
                event = dict(type=kind, source=ref(x, text), status='unmatched')
                if reason:
                    event['reason'] = reason[0]
                events.append(event)
                if text in (x.get('ignoredEvents') or []):
                    event['status'] = 'ignored'
                    continue
                if kind in ('conditional', 'unverified'):
                    event['status'] = 'waiting'
                    if kind == 'conditional':
                        conditions.append((event, x, text))
                    continue
                when = _due(token, x['day'])
                if token and not when:
                    event['status'] = 'invalid'
                    continue
                if kind == 'rescheduled' and verb and not verb.startswith('@'):
                    literal = verb + obj
                    if any(c[4].get('flow', {}).get('actor') for c in index[False, literal]):
                        obj, verb = literal, ''
                risk = kind == 'resolved'
                def eligible(c):
                    return ((not x.get('parent') or x['parent'] == c[0]['id']) and (not verb or verb == c[2])
                            and (kind != 'started' or not c[4].get('flow'))
                            and (kind != 'resumed' or c[4].get('flow', {}).get('dependency'))
                            and (kind not in ('followed', 'received', 'accepted', 'rejected') or c[4].get('flow', {}).get('actor'))
                            and (kind != 'completed' or not c[4].get('flow', {}).get('actor')))
                if risk or kind in ('supplied', 'missing'):
                    for c in dependencies[obj.removesuffix('不足')]:
                        if (c[4]['done'] or not c[4].get('flow', {}).get('dependency')
                                or instant(c[0]) == instant(x) or not eligible(c)):
                            continue
                        if kind == 'missing':
                            c[4].pop('ready', None)
                        else:
                            c[4]['ready'] = event['source']
                        event['status'] = 'suggested'
                    if kind in ('supplied', 'missing'):
                        continue
                link = next((b for b in x.get('eventLinks') or [] if b['text'] == text), None)
                choices = [c for c in index[risk, obj] if eligible(c)]
                if not choices or link:
                    choices = [c for c in suffix[risk, obj[-2:]] if eligible(c) and c[5].endswith(obj)]
                if link:
                    choices = [c for c in choices if c[0]['id'] == link['id'] and len(c[1]) == link['length']
                               and (c[0]['title'] + '\n' + c[0]['body']).find(c[1]) == link['offset']
                               and len(c[0].get('versions') or []) + 1 == link['version']]
                    if not choices:
                        event['status'] = 'stale'
                        continue
                # Account for all candidate occurrences before choosing an active one.
                for c in choices:
                    if (link or c[5] == obj) and instant(c[0]) != instant(x):
                        contenders[c[0]['id'], c[1]].append((event, kind, when))
                if not link and len(choices) > 1:
                    active = [c for c in choices if not c[3] and c[4]['done'] == (kind in revives)]
                    choices = active or choices
                if not choices:
                    continue
                target, quote, _, manual, item, matched = choices[0]
                if len(choices) != 1 or instant(target) == instant(x) or (not link and matched != obj):
                    event['status'] = 'ambiguous'
                    continue
                event['target'] = ref(target, quote)
                event['workId'] = item['workId']
                pending.append((event, target, quote, manual, when, kind, x, item))
        flush()
    for event, x, text in conditions:
        key = (x['id'], x['p'], bool(x.get('demo')), len(x.get('versions') or []) + 1,
               (x['title'] + '\n' + x['body']).find(text), len(text))
        matches = activations[key]
        if len(matches) == 1 and matches[0]['day'] >= x['day']:
            event.update(status='activated', target=ref(matches[0], matches[0]['title']))
        elif len(matches) > 1:
            event['status'] = 'conflict'
    return facts, states, events

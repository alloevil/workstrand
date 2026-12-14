"""Replay exact, source-backed work updates within one scoped project."""
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
import json
import re

spec = json.loads(Path(__file__).with_name('capture.json').read_text('utf-8'))['events']


def _compile(pattern):
    return re.compile(pattern.replace('<date>', spec['date']).replace('<verb>', spec['verb'])
                      .replace('<past>', '|'.join(spec['past'])), re.I)


conditional = _compile(spec['conditional'])
_guard = _compile(spec['guard'])
_uncertainty = _compile(spec['uncertain'])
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
    action = _action.match(obj)
    if action and not verb:
        verb, obj = action.groups()
    verb = spec['past'].get(verb, verb)
    return _article.sub('', obj).strip(), '' if verb in ('completed', '完成') else verb


def uncertain(text):
    return _uncertainty.search(text) and _change_cue.search(text)


def parse(text):
    if not text or text.endswith(('?', '？')):
        return None
    if uncertain(text):
        return ('unverified', '', '', '')
    if len(text) > 240:
        return None
    if conditional.search(text):
        return ('conditional', '', '', '')
    if _guard.search(text):
        return None
    normalized = _clean(text)
    for kind, pattern, order in _rules:
        match = pattern.match(normalized)
        if match:
            parts = dict(zip(order, match.groups()))
            name = parts['shortage'] + '不足' if 'shortage' in parts else parts['object']
            obj, verb = _subject(name, parts.get('verb') or '', kind == 'resolved')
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


def replay(scoped, evidence, ref):
    """Use the same conservative transitions as src/events.js. Never modify the input."""
    index, suffix = defaultdict(list), defaultdict(list)
    states, facts, events = {}, {}, []
    def instant(x):
        return x['day'], x.get('time') or '00:00', x.get('createdAt') or ''

    for x in sorted(scoped, key=lambda row: (instant(row), row['id'])):
        updates = {}
        facts[x['id']] = list(dict.fromkeys(evidence(x, updates)))
        for quote, kind, _ in facts[x['id']]:
            if kind not in ('todo', 'risk'):
                continue
            risk = kind == 'risk'
            obj, verb = _subject(quote, risk=risk)
            manual = quote in (x.get('closed') or []) and not risk
            item = dict(done=manual)
            states[x['id'], quote] = item
            if len(obj) >= 2:
                entry = (x, quote, verb, manual, item, obj)
                index[risk, obj].append(entry)
                suffix[risk, obj[-2:]].append(entry)

        for text, (kind, obj, verb, token) in updates.items():
            event = dict(type=kind, source=ref(x, text), status='unmatched')
            events.append(event)
            if text in (x.get('ignoredEvents') or []):
                event['status'] = 'ignored'
                continue
            if kind in ('conditional', 'unverified'):
                event['status'] = 'waiting'
                continue
            when = _due(token, x['day'])
            if token and not when:
                event['status'] = 'invalid'
                continue
            risk = kind == 'resolved'
            def eligible(c):
                return (not x.get('parent') or x['parent'] == c[0]['id']) and (not verb or verb == c[2])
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
            if not link and len(choices) > 1:
                active = [c for c in choices if not c[3] and c[4]['done'] == (kind == 'reopened')]
                choices = active or choices
            if not choices:
                continue
            target, quote, _, manual, item, matched = choices[0]
            if len(choices) != 1 or instant(target) == instant(x) or (not link and matched != obj):
                event['status'] = 'ambiguous'
                continue
            event['target'] = ref(target, quote)
            if manual or item['done'] != (kind == 'reopened'):
                event['status'] = 'blocked'
                continue
            event['status'] = 'applied'
            previous = '' if item.get('state') == 'reopened' else item.get('when') or _due(quote, target['day'])
            if kind == 'reopened':
                item.pop('when', None)
            if when:
                event['before'] = previous
                event['when'] = item['when'] = when
            if kind == 'completed':
                deadline = previous
                if deadline:
                    event['daysEarly'] = (date.fromisoformat(deadline) - date.fromisoformat(x['day'])).days
            item.update(done=kind not in ('reopened', 'rescheduled'), state=kind, update=event['source'])
    return facts, states, events

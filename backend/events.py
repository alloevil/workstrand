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


_alias = _compile(spec['alias'])
_context_date = _compile(spec['contextDate'])
_flows = [(mode, _compile(pattern), order.split('-')) for mode, pattern, order in spec['flow']]


def _flow_text(text):
    return re.sub(r'^#[^\s，,。]+\s+', '', text).rstrip('。.！!').strip()


def flow(text):
    if len(text) > 240 or conditional.search(text) or qualifier(text) or text.endswith(('?', '？')):
        return None
    plain = _flow_text(text)
    for mode, pattern, order in _flows:
        match = pattern.match(plain)
        if match:
            value = dict(zip(order, (v.strip() for v in match.groups())))
            if not all(value.values()) or value.get('actor', '').lower() in ('我', '我们', '他们', '她们', '对方', 'i', 'we', 'they'):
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
_ordinary_updates = ('conditional', 'unverified', 'resolved', 'supplied', 'missing')
_ordinary_rules = [pattern for kind, pattern, _ in _rules if kind in _ordinary_updates]
_prefix, _lead, _article = (_compile(spec[name]) for name in ('prefix', 'lead', 'article'))
_before = _compile(r'^<date>(?:之前|前)?\s*')
_after = _compile(r'\s+(?:(?:by|on) )?<date>$')
_action = _compile(r'^(<verb>)(?![a-z])\s*(?:的)?(.{2,80})$')
_date = _compile('<date>')


_delivery_guard = _compile(spec['deliveryGuard'])


def delivery_event(x):
    """Require both grounded metadata and an independently readable, single delivery."""
    m = x.get('organised') or {}
    event = m.get('event') or {}
    if (x.get('captureMode') != 'semantic' or not x.get('p') or x.get('wiki') or x.get('taskAction')
            or not isinstance(event, dict) or event.get('type') != 'delivery'):
        return None
    raw, excerpt, span = m.get('raw'), m.get('evidence'), event.get('span')
    if (not isinstance(raw, str) or raw.strip() != (x['title']+'\n'+x['body']).strip()
            or not isinstance(excerpt, str) or not excerpt.strip() or not isinstance(span, list)
            or len(span) != 2 or not all(type(i) is int for i in span)):
        return None
    encoded = raw.encode('utf-16-le')
    a, b = span
    q = raw.strip().rstrip('。.！!').strip()
    if (not 0 <= a < b <= len(encoded)//2 or encoded[2*a:2*b] != excerpt.encode('utf-16-le')
            or not q or _delivery_guard.search(q) or _guard.search(q) or caveat.search(q)
            or conditional.search(q) or qualifier(q) or x.get('corrections') or x.get('decisions')):
        return None
    stage = event.get('stage')
    if stage in ('promised', 'requested'):
        track = flow(q)
        if track and track['mode'] == ('promise' if stage == 'promised' else 'waiting'):
            return q
    elif stage in ('received', 'accepted', 'rejected'):
        change = parse(q)
        if change and change[0] == stage and change[2].startswith('@'):
            return q
    return None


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
    normalized = _clean(text)
    if match := _receipt_correction.match(normalized):
        return 'rejected', (match[1] or match[2]).strip(), '', ''
    for rule in _corrections:
        m = rule.match(normalized)
        if m:
            return ('corrected', *_subject(m[1], m[2]), '')


def qualification(text, heading=None):
    if not heading and correction(text):
        return None
    if (not heading and any(expr.match(_clean(text)) for kind, expr, _ in _rules if kind in ('returned','missing')) and not qualifier(text)
            and not _guard.search(text) and not conditional.search(text)):
        return None
    if conditional.search(text) or not (_change_cue.search(text) or flow(text) or _context_date.match(_clean(text))):
        return None
    reason = qualifier(text) or heading
    if reason:
        return reason
    if _guard.search(text):
        return 'context'
    if (parse(text) or ('',))[0] == 'received' or flow(text):
        return None
    chunks = [s.strip() for s in re.split('[，,]', text)]
    if len(chunks) > 1 and not all((_followup if i else _cause).match(s) or parse(s)
                                   for i, s in enumerate(chunks)):
        return 'context'
    return None


def may_change_projection(text):
    """Conservative test for a plain, non-legacy sentence or clause.

    A qualification requires a change cue, a flow or a contextual date.
    Include every other rule replay accepts without an explicit action.
    Do not require actors, dates or guards to pass this preliminary check.
    """
    if conditional.search(text) or _change_cue.search(text):
        return True
    plain = _flow_text(text)
    if any(pattern.match(plain) for _, pattern, _ in _flows):
        return True
    normalized = _clean(text)
    return bool(_context_date.match(normalized) or any(p.match(normalized) for p in _ordinary_rules))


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
    if implicit := _context_date.match(normalized):
        return 'rescheduled', '', '', implicit[1]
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
            year, month, dom = map(int, re.findall('[0-9]+', token))
            return date(year, month, dom).isoformat()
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


def proposal(x, candidate):
    """Accept only a complete, literal line. The model cannot supply an outcome."""
    if not isinstance(candidate, dict) or not x.get('p') or x.get('wiki'):
        return None
    quote, mode = candidate.get('quote'), candidate.get('mode')
    keys = spec['frames'].get(mode) if isinstance(mode, str) else None
    if not keys or set(candidate) != {'quote', 'mode', *keys} or not isinstance(quote, str):
        return None
    record = x['title'] + '\n' + x['body']
    if (len(quote) > 240 or quote not in record.splitlines() or record.count(quote) != 1
            or quote != quote.strip() or re.search(r'[。！？?;；]|[.]\s', quote.rstrip('。.！!'))
            or qualifier(record) or caveat.search(record) or conditional.search(record)
            or _guard.search(record) or parse(quote) or flow(quote)
            or any(c['text'] == quote for c in x.get('corrections') or [])
            or any(c['quote'] == quote for c in x.get('decisions') or [])):
        return None
    spans = []
    for key in keys:
        token = candidate[key]
        if (not isinstance(token, str) or token != token.strip() or token not in quote
                or not (1 if key == 'actor' else 2) <= len(token) <= (35 if key == 'actor' else 60)
                or re.search(r'[|，,。!?！？]', token)):
            return None
        if key == 'actor' and token.lower() in ('我', '我们', '他们', '对方', 'i', 'we', 'they'):
            return None
        if key == 'date' and (not _date.fullmatch(token) or not _due(token, x['day'])):
            return None
        start = quote.index(token)
        end = start + len(token)
        if any(start < b and a < end for a, b in spans):
            return None
        spans.append((start, end))
    return dict(candidate)


def confirmed_flow(x, text):
    review = x.get('interpretation')
    if (not isinstance(review, dict) or review.get('project') != x.get('p')
            or review.get('version') != 1 + len(x.get('versions') or [])
            or review.get('day') != x['day'] or review.get('accepted') is not True):
        return None
    value = proposal(x, review.get('candidate'))
    if value and value.pop('quote') == text:
        return value
    return None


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
    return dict(x, closed=sorted(closed), checks=[c for c in x['checks'] if c['day'] <= day])


def task_actions(x):
    """A click is explicit. A model change must cite this exact source."""
    manual = x.get('taskAction')
    changes = [manual] if manual else (x.get('knowledge') or {}).get('taskUpdates', [])
    valid = ('followed', 'received', 'accepted', 'rejected', 'resumed') if manual else ('completed', 'cancelled', 'reopened', 'rescheduled')
    if not isinstance(changes, list) or len(changes) > 80:
        return []
    seen = set()
    for c in changes:
        if (not isinstance(c, dict) or c.get('action') not in valid or not isinstance(c.get('workId'), str)
                or c['workId'] in seen or type(c.get('version')) is not int or not isinstance(c.get('quote'), str)
                or not c['quote'].strip() or c['quote'] not in x['title']+'\n'+x['body']):
            return []
        if c['action'] == 'rescheduled' and (not isinstance(c.get('when'), str)
                or not c['when'] or _due(c['when'], x['day']) != c['when']):
            return []
        seen.add(c['workId'])
    return changes


def replay(scoped, evidence, ref):
    """Use the same conservative transitions as src/events.js. Never modify the input."""
    index, suffix = defaultdict(list), defaultdict(list)
    states, facts, events = {}, {}, []
    targets = {}
    def tracked(c):
        return c[0].get('taskMode') == 'legacy' or grounded[c[0]['id']] == c[1]

    def instant(x):
        return x['day'], x.get('time') or '00:00', x.get('createdAt') or ''

    revives = ('reopened', 'corrected', 'returned')
    pending, contenders = [], defaultdict(list)
    dependencies = defaultdict(list)
    aliases, deliveries = defaultdict(set), []

    def actor_key(verb):
        if not verb.startswith('@') or verb == '@resume' or verb not in aliases:
            return verb
        names = aliases[verb]
        return next(iter(names)) if len(names) == 1 else None
    conditions, activations = [], defaultdict(list)

    def flush():
        for group in contenders.values():
            if len({(kind, when) for _, kind, when in group}) > 1:
                for event, *_ in group:
                    event['status'] = 'conflict'
        for event, target, quote, manual, when, kind, x, item in pending:
            # A contrary verdict without a new receipt disputes the last
            # decision. Preserve its history, but withhold current proof.
            if (item.get('state'), kind) in (('accepted', 'rejected'), ('rejected', 'accepted')):
                item['disputed'] = True
                event['status'] = 'conflict'
                continue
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
            item.pop('disputed', None)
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
    grounded = {x['id']: delivery_event(x) for x in ordered}
    for _, batch in groupby(ordered, key=instant):
        inputs = []
        for x in batch:
            updates = {}
            facts[x['id']] = []
            for quote, kind, origin in dict.fromkeys(evidence(x, updates)):
                track = (flow(quote) or confirmed_flow(x, quote)) if kind == 'todo' else None
                if ((x.get('taskMode') == 'legacy' and origin == 'rule' or grounded[x['id']] == quote)
                        and track and track['mode'] == 'promise' and x.get('p')
                        and quote not in (x.get('closed') or []) and quote not in (x.get('ignoredEvents') or [])
                        and _due(track['date'], x['day'])):
                    obj, verb = track['topic'].lower(), '@' + track['actor'].lower()
                    who = actor_key(verb)
                    matches = [c for c in index[False, obj] if tracked(c) and who and actor_key(c[2]) == who
                               and c[4].get('flow', {}).get('actor')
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
                done = quote in (x.get('closed') or []) and not risk
                manual = done or (not risk and any(c['quote']==quote for c in x.get('checks') or []))
                item = dict(done=done, workId=work_id(x, kind, quote))
                if track:
                    obj = track['topic'].lower()
                    verb = '@' + track.get('actor', 'resume').lower()
                    item['flow'] = track
                    if track.get('date') and (due := _due(track['date'], x['day'])):
                        item['when'] = due
                states[x['id'], quote] = item
                if not risk:
                    targets[item['workId']] = (x, quote, manual, item)
                if len(obj) >= 2:
                    entry = (x, quote, verb, manual, item, obj)
                    index[risk, obj].append(entry)
                    if track and track.get('actor'):
                        deliveries.append(entry)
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
            for change in task_actions(x):
                text, kind = change['quote'], change['action']
                target = targets.get(change['workId'])
                if not target or not x.get('p') or text in (x.get('ignoredEvents') or []):
                    continue
                prior, quote, manual, item = target
                if (prior['p'] != x['p'] or bool(prior.get('demo')) != bool(x.get('demo'))
                        or instant(prior) >= instant(x) or change['version'] != 1 + len(prior.get('versions') or [])
                        or x.get('parent') and x['parent'] != prior['id']
                        or item.get('state') == 'accepted'
                        or bool(item.get('flow')) != bool(x.get('taskAction'))):
                    continue
                event = dict(type=kind, source=ref(x, text), target=ref(prior, quote), workId=change['workId'],
                             status='unmatched', origin='user' if x.get('taskAction') else 'model')
                events.append(event)
                when = change['when'] if kind == 'rescheduled' else ''
                contenders[prior['id'], quote].append((event, kind, when))
                pending.append((event, prior, quote, manual, when, kind, x, item))
            for text, (kind, obj, verb, token, *reason) in updates.items():
                if x.get('taskMode') != 'legacy' and grounded[x['id']] != text and kind not in _ordinary_updates:
                    continue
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
                    # A noun such as “review report” can start with an action word.
                    # Recover the original object, including spaces, from the matched rule.
                    for action, pattern, names in _rules:
                        if action != kind or 'actor' in names:
                            continue
                        match = pattern.match(_clean(text))
                        if not match:
                            continue
                        fields = dict(zip(names, match.groups()))
                        literal = fields['object'].strip().removeprefix('the ')
                        if not fields.get('verb') and any(c[4].get('flow', {}).get('actor')
                                                          for c in index[False, literal]):
                            obj, verb = literal, ''
                        break
                risk = kind == 'resolved'
                who = actor_key(verb)
                if who is None:
                    event['status'] = 'conflict'
                    continue
                def eligible(c):
                    return ((risk or kind in ('supplied','missing') or c[0].get('taskMode') == 'legacy'
                             or grounded[x['id']] == text and tracked(c))
                            and (grounded[x['id']] != text or c[5] == obj)
                            and (not x.get('parent') or x['parent'] == c[0]['id']) and (not verb or who == actor_key(c[2]))
                            and (kind != 'started' or not c[4].get('flow'))
                            and (kind != 'resumed' or c[4].get('flow', {}).get('dependency'))
                            and (kind not in ('followed', 'received', 'accepted', 'rejected')
                                 or c[4].get('flow', {}).get('actor')
                                 or kind == 'rejected' and verb.startswith('@') and c[5] == obj
                                 and c[4].get('state') == 'accepted')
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
                if kind == 'rescheduled' and not obj:
                    choices = [c for c in deliveries if eligible(c) and not c[4]['done']
                               and c[4].get('flow', {}).get('actor') and c[4].get('state') != 'received'
                               and instant(c[0]) != instant(x)]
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
        # Withhold proofs when a saved classification missed an explicit later
        # transition. Do not rewrite the source, apply a guessed change or undo
        # an explicit opt-out. A later applied event can resolve the dispute.
        for x, _ in inputs:
            if (grounded[x['id']] or x.get('captureMode') != 'semantic' or x.get('taskAction')
                    or not (x.get('organised') or {}).get('event') or x.get('corrections')):
                continue
            q = (x['title']+'\n'+x['body']).strip().rstrip('。.！!').strip()
            change = parse(q)
            if (not change or change[0] not in ('received','accepted','rejected')
                    or not change[2].startswith('@') or q in (x.get('ignoredEvents') or [])):
                continue
            kind, obj, verb, _ = change
            who = actor_key(verb)
            for target, _, actor, manual, item, _ in index[False,obj]:
                if (who and who == actor_key(actor) and not manual and instant(target) < instant(x)
                        and (not x.get('parent') or x['parent'] == target['id']) and item.get('state') != kind):
                    item['disputed'] = True
        for x, _ in inputs:
            for line in (x['title'] + '\n' + x['body']).splitlines():
                m = _alias.match(line.strip().lower())
                if m and m[1].strip() and m[2].strip():
                    aliases['@' + m[1].strip()].add('@' + m[2].strip())
    for event, x, text in conditions:
        key = (x['id'], x['p'], bool(x.get('demo')), len(x.get('versions') or []) + 1,
               (x['title'] + '\n' + x['body']).find(text), len(text))
        matches = activations[key]
        if len(matches) == 1 and matches[0]['day'] >= x['day']:
            event.update(status='activated', target=ref(matches[0], matches[0]['title']))
        elif len(matches) > 1:
            event['status'] = 'conflict'
    return facts, states, events

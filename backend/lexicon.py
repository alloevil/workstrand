"""Offline concept hints. Only the public vocabulary is compiled, never user text."""
from collections import Counter, defaultdict
from itertools import groupby
import re

from .terminology import GROUPS, TERMS, normal
from .work_terms import CONCEPTS


def _words(text):
    # Keep part numbers and English words whole, including underscores.
    text = re.sub(r'(?<=[a-z])-(?=[a-z])', ' ', normal(text).replace('‐','-'))
    return re.findall(r'[a-z0-9_]+(?:-[0-9][a-z0-9_]*)*|[^\s]|[\r\n\u2028\u2029]', text)


def _forms(words, role):
    """Inflect known English heads, never stem arbitrary input words."""
    yield tuple(words)
    last = words[-1]
    if not re.fullmatch('[a-z]{3,}', last) or last.endswith(('es', 'ed')):
        return
    if last.endswith('s') and not last.endswith('ss'):
        return
    ies = re.search('[^aeiou]y$', last)
    plural = (last[:-1]+'ies' if ies else
              last+'es' if last.endswith(('ss','x','z','ch','sh')) else last+'s')
    yield (*words[:-1], plural)
    if role == 'action' and len(words) == 1 and not last.endswith(('ing','tion','ment','ance','ence')):
        stem = last[:-1] if last.endswith('e') else last
        if re.search('[^aeiou][aeiou][bdgmnpt]$', last) and len(last) <= 4:
            stem += last[-1]
        yield (*words[:-1], stem+'ing')
        yield (*words[:-1], last[:-1]+'ied' if ies else stem+'ed')


_OF = ('of', '')
_LINKS = 'the a an is are was were has have had been being be 的 已 了 正在 已经 进行 发生 出现'.split()
_BREAKS = set('and or but while versus 和 与 及 而 或 但'.split())
_CLAUSES = re.compile(r'[。！？!?;；\r\n\u2028\u2029]|\.(?=\s|$)')
_COUNTER_CLAUSES = re.compile(_CLAUSES.pattern + r'|[,，]')
_DENIAL_PREFIX = re.compile(r"^(?:并未|尚未|仍未|未|没有|从未|(?P<english>didn['’]t|did\s+not|"
                            r"(?P<past>never|not\s+yet))\s+)")
_COUNTER = re.compile(r"[未没无不]|(?<![a-z0-9_])(?:not|never|no|without|cannot)(?![a-z0-9_])|n['’]t(?![a-z0-9_])")
_PROHIBITION = re.compile(r"^(?:请勿|请?不要|(?:please\s+)?do(?:\s+not|n['’]t)(?![a-z0-9_]))")


def _statement_link(word, before, after):
    if before is None or after is None:  # adjacent skipped links
        return False
    if word in ('the', 'a', 'an'):
        return after == 'object'
    if word in ('is', 'are', 'was', 'were', 'has', 'have', 'had', 'been', 'be'):
        return before == 'object' and after in ('action', 'attribute')
    if word == '的':
        return before in ('object', 'action', 'attribute') and after in ('object', 'action', 'attribute')
    if word in ('已', '已经'):
        return after == 'action'
    return word == '了' and before == 'action' and after in ('object', '')


def _order(keys):
    """An explicit 'of' reverses two groups. Never freely permute subjects."""
    if _OF not in keys:
        return keys
    i = keys.index(_OF)
    if i and i+1 < len(keys) and keys.count(_OF) == 1:
        return keys[i+1:] + keys[:i]
    return ()


def _correct_doubling(literals, guesses):
    """Correct a single action's guesses from its explicit -ing spellings."""
    added = set()
    for literal in literals:
        base = literal[0]
        if len(literal) != 1 or not re.fullmatch('[a-z]{2,}[b-df-hj-np-tv-z]', base):
            continue
        stem = base + base[-1]
        if (stem+'ing',) not in literals or (base+'ing',) in literals:
            continue
        guesses.discard((base+'ing',))
        guesses.discard((base+'ed',))
        past = (stem+'ed',)
        if base.endswith('set'):  # unchanged past, including compounds
            guesses.discard(past)
        elif past not in guesses and past not in literals:
            guesses.add(past)
            added.add(past)
    return added


class Lexicon:
    def __init__(self, concepts, *, extra=None):
        self.index = defaultdict(dict)
        self.explicit = set()
        self.corrected = set()
        inferred = defaultdict(set)
        for role, groups in concepts.items():
            for number, group in enumerate(groups):
                owner = (role, number)
                literals, guesses = set(), set()
                for term in group:
                    forms = _forms(_words(term), role)
                    literal = next(forms)
                    literals.add(literal)
                    guesses.update(forms)
                    self.explicit.add((owner, literal))
                    self.index[literal[0]].setdefault(literal, set()).add(owner)
                if role == 'action':
                    for form in _correct_doubling(literals, guesses):
                        self.corrected.add((owner, form))
                for form in guesses:
                    inferred[form].add(owner)
        # Explicit states (e.g. a past participle) outrank guessed verb forms.
        for form, senses in inferred.items():
            self.index[form[0]].setdefault(form, senses)
        for link in _LINKS:
            form = tuple(_words(link))
            self.index[form[0]].setdefault(form, set())
        # Supplemental spellings are exact, with no automatic inflections.
        self.extra = extra or {}
        for form, owner in self.extra.items():
            self.index[form[0]][form] = {owner}
        self.lengths = {k: sorted({len(v) for v in forms}, reverse=True)
                        for k, forms in self.index.items()}

    def _scan(self, text, *, skip_links=True):
        words = _words(text)
        i = skipped = 0
        previous = None
        while i < len(words):
            word = words[i]
            for n in self.lengths.get(word, ()):
                form = tuple(words[i:i+n])
                senses = self.index[word].get(form)
                if senses is not None:
                    i += len(form)
                    break
            else:
                i += 1
                form = (word,)
                senses = {_OF if word == 'of' else ('literal', word)}
            # A may designate a model, particularly after a noun or before Han text.
            if word == 'a' and not senses and (not previous or previous[0] not in ('action','of')
                    or i == len(words) or not re.fullmatch('[a-z]{2,}', words[i])):
                senses = {('literal', word)}
            if skip_links and not senses and skipped < 3:
                skipped += 1
                continue
            skipped = 0
            previous = (next(iter(senses)) if len(senses) == 1 and word not in _BREAKS
                        and word[0].isalnum() else None)
            yield previous, form

    def _whole(self, text, target):
        """Check the entire phrase for ranking only. Denials stay intact in results."""
        if len(text) > 80 or text.splitlines() != [text] or '[excluded]' in text:
            return False
        text = normal(text.strip())
        denial = _DENIAL_PREFIX.match(text)
        if denial:
            text = text[denial.end():]
        if text.endswith(('.', '。')):
            text = text[:-1]
        parts = list(self._scan(text, skip_links=False))
        roles = [''] + [key[0] if key else None for key, _ in parts] + ['']
        if denial and denial['english']:
            if roles[1] != 'action':
                return False
            verb = parts[0][1][-1]
            if denial['past']:
                if not verb.endswith('ed'):
                    return False
            elif parts[0] not in self.explicit or verb.endswith(('ed', 'ing')):
                return False
        for i, (key, form) in enumerate(parts):
            if key is None:
                if not _statement_link(''.join(form), roles[i], roles[i+2]):
                    return False
            elif key[0] == 'action' and form[-1].endswith('ing'):
                # A registered action name can still follow a progressive auxiliary.
                if (key, form) not in self.explicit or (denial and denial['english']) or roles[i] is None:
                    return False
        return _order(tuple(key for key, _ in parts if key)) == target

    def _counter(self, field):
        """A possible counterexample is a navigation hint, not a factual verdict."""
        text = normal(field.strip())
        if not _COUNTER.search(text) or _PROHIBITION.match(text):
            return False
        if re.match(r'never\s+', text):
            key, form = next(self._scan(text.removeprefix('never'), skip_links=False), (None, ()))
            if (key and key[0] == 'action' and (key, form) in self.explicit
                    and not form[-1].endswith(('ed', 'ing'))):
                return False
        return True

    def candidates(self, query, visible, *, protected=()):
        """Rank whole phrases within one visible field. Unknown modifiers stay literal."""
        if not query.strip() or len(query) > 80:
            return []
        parsed = list(self._scan(query))
        keys = tuple(key for key, _ in parsed)
        target = _order(keys)
        if not target or None in target or all(k[0] == 'literal' for k in target):
            return []
        if self.extra:
            if not any(key in self.extra.values() for key in target):
                return []
            # A complete model identifier (including a masked project name)
            # can qualify a concept. Unknown words cannot do so by themselves.
            count = sum(role != 'literal' or bool(re.fullmatch(r'[a-z]+-?\d+[a-z0-9_-]*', value))
                        for role, value in target)
            if count < 2:
                return []
        variants = {target}
        if len(target) > 1 and sum(k[0] == 'action' for k in target) == 1:
            if target[0][0] == 'action':
                variants.add(target[1:] + target[:1])
            if target[-1][0] == 'action':
                variants.add(target[-1:] + target[:-1])
        starts = set(target)
        def quality(text):
            best = 0
            if self.extra:
                # A supplemental match must exhaust one short clause. Never
                # lift a phrase out of a longer identifier or noun phrase.
                for clause in _CLAUSES.split(text):
                    clause = clause.strip()
                    if not clause or len(clause) > 80:
                        continue
                    parts = list(self._scan(clause))
                    order = _order(tuple(k for k, _ in parts))
                    if order in variants and any(form in self.extra for _, form in parsed + parts):
                        best = max(best, 2 if order == target else 1)
                return best
            parts = list(self._scan(text))
            for i, (key, _) in enumerate(parts):
                if key not in starts:
                    continue
                for size in (len(target), len(target)+1):
                    window = parts[i:i+size]
                    # In "X replaced Y", X is the actor. Only Y is a safe
                    # match for the object of an action-first search.
                    if size > 1 and window[-1][0] and window[-1][0][0] == 'action':
                        j = i + size
                        while j < len(parts) and parts[j][0] and parts[j][0][0] == 'attribute':
                            j += 1
                        # A following action can head a noun phrase, e.g. "test report".
                        if (window[-1] in self.corrected and j < len(parts)
                                and parts[j][0] and parts[j][0][0] == 'action'):
                            continue
                        if j < len(parts) and parts[j][0] and parts[j][0][0] in ('object','literal'):
                            continue
                    if window == parsed:
                        return 3
                    order = _order(tuple(k for k, _ in window))
                    if order in variants:
                        best = max(best, 2 if order == target else 1)
            return best
        hits = []
        fields = {}
        for row in visible.values():
            body_score = quality(row['body'])
            score = max(quality(row['title']), body_score)
            if score:
                hits.append((score, row['day'], row['id']))
                if body_score or not row['body'].strip():
                    fields[row['id']] = row['body'] if body_score else row['title']
        hits.sort(reverse=True)
        if (self.extra or len(hits) < 2 or len(target) < 2 or any(k[0] == 'literal' for k in target)
                or not self._whole(query, target)):
            return [key for _, _, key in hits]
        # Reserve at most one possible counterexample and one whole statement
        # per score. All remaining leads retain their relative order.
        result = []
        for _, tied in groupby(hits, key=lambda hit: hit[0]):
            ids = [key for _, _, key in tied]
            counter = statement = denial = None
            for key in ids:
                if key in protected or key not in fields:
                    continue
                field = fields[key]
                # A negative marker in another clause cannot qualify this match.
                if any(self._counter(part) and quality(part) for part in _COUNTER_CLAUSES.split(field)):
                    if counter is None:
                        counter = key
                    if denial is None and self._whole(field, target):
                        denial = key
                elif statement is None and self._whole(field, target):
                    statement = key
            # A complete denial anywhere in the group outranks a possible one.
            first = dict.fromkeys(k for k in (denial or counter, statement) if k is not None)
            result.extend(first)
            result.extend(k for k in ids if k not in first)
        return result


def _role(domain):
    return ('action' if domain in ('state','condition','communication') else
            'attribute' if domain in ('medium','measurement') else 'object')


def _public_terms():
    groups = {role: list(values) for role, values in CONCEPTS.items()}
    known = {normal(term) for values in groups.values() for group in values for term in group}
    for domain, values in TERMS.items():
        role = _role(domain)
        for value in values:
            group = value.split('|')
            if known.isdisjoint(group):
                groups.setdefault(role, []).append(group)
                known.update(group)
    return groups


def _overlap(concepts, terms, primary):
    """Join only on explicit bilingual anchors in the original vocabulary."""
    native = defaultdict(set)
    for role, groups in concepts.items():
        for i, group in enumerate(groups):
            for word in group:
                native[tuple(_words(word))].add((role, i))
    sources = [(_role(domain), {tuple(_words(word)) for word in group.split('|')})
               for domain, groups in terms.items() for group in groups]
    counts = Counter(form for _, forms in sources for form in forms)
    extra = {}
    for role, forms in sources:
        anchors = forms.intersection(native)
        if not (any(re.fullmatch(r'[\u3400-\u9fff]+', ''.join(f)) for f in anchors)
                and any(re.fullmatch('[a-z]+', ''.join(f)) for f in anchors)):
            continue
        owners = {owner for form in anchors for owner in native[form]}
        if len(owners) != 1:
            continue
        owner, = owners
        if owner[0] != role:
            continue
        for form in forms - anchors:
            if (len(''.join(form)) > 1 and counts[form] == 1
                    and form not in primary.index.get(form[0], {})):
                extra[form] = owner
    return extra


_groups = _public_terms()
_primary = Lexicon(_groups)
_secondary = Lexicon(_groups, extra=_overlap(CONCEPTS, TERMS, _primary))


def candidates(query, visible, *, supplemental=True, protected=()):
    hits = _primary.candidates(query, visible, protected=protected)
    return hits if hits or not supplemental else _secondary.candidates(query, visible)


def topics(text):
    """Unique registered concepts only. Never infer identities from modifiers."""
    return {key for key, _ in _primary._scan(text)
            if key and key[0] in ('attribute', 'action', 'object')}


def _pair(text):
    """Require two explicit concepts. No skipped links or inferred verb tenses."""
    if not text or len(text) > 80:
        return ()
    parts = list(_primary._scan(text, skip_links=False))
    if len(parts) != 2 or any(key is None for key, _ in parts):
        return ()
    keys = tuple(key for key, _ in parts)
    if {k[0] for k in keys} != {'action', 'object'}:
        return ()
    for (role, number), form in parts:
        if number >= len(CONCEPTS[role]):
            return ()
        group = CONCEPTS[role][number]
        # An object that also describes a condition is not a safe target.
        if role == 'object' and any(GROUPS[t][0] in ('condition', 'incident', 'state')
                                    for t in group if t in GROUPS):
            return ()
        if not any(tuple(_words(term)) == form for term in group):
            return ()
    return keys


def _denies_pair(clause, target):
    """Only a complete, same-order denial can take a positive lead's slot."""
    if target[0][0] != 'action' or len(clause) > 80:
        return False
    text = normal(clause)
    denial = _DENIAL_PREFIX.match(text)
    if not denial or denial['past']:
        return False
    pair = text[denial.end():].strip()
    if _pair(pair) != target or not _primary._whole(clause, target):
        return False
    if not denial['english']:
        return bool(re.fullmatch(r'[\u3400-\u9fff \t]+', pair))
    # Action groups also contain nouns. Require an independently registered
    # participle of the entire action, including any trailing words.
    if not re.fullmatch(r'[a-z]+(?:[ \t]+[a-z]+)+', pair):
        return False
    _, action = next(_primary._scan(pair, skip_links=False))
    verb, *tail = action
    stems = (verb, verb.removesuffix('e'), verb + verb[-1])
    return any((target[0], (stem + 'ing', *tail)) in _primary.explicit for stem in stems)


def fill(query, existing, rows):
    """At most one whole-clause lead behind partial lexical matches."""
    target = _pair(query)
    if not target or _primary.candidates(query, existing):
        return None
    best = denial = None
    for row in rows:
        if '[excluded]' in row['title'] or '[excluded]' in row['body']:
            continue
        # Use the same field as verbatim review. Keep questions and commas intact.
        field = row['body'].strip() or row['title']
        rank = row['day'], row['id']
        for clause in re.split(r'[。;；]|\.(?=\s|$)', field):
            clause = clause.strip()
            if (best is None or rank > best) and _pair(clause) == target:
                best = rank
            elif (denial is None or rank > denial) and _denies_pair(clause, target):
                denial = rank
    if best and denial and denial[0] >= best[0]:
        return denial[-1]
    return best and best[-1]

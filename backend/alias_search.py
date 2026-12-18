"""Project-scoped, single-hop aliases for short, qualified searches."""
from collections import defaultdict
import re

from . import lexicon
from .memory_engine import visible_quote
from .terminology import contains, normal


def _fold(text):
    text = re.sub(r'[ \t]+', ' ', normal(text)).strip()
    return re.sub(r'(?<=[\u3400-\u9fff]) | (?=[\u3400-\u9fff])', '', text)


def _spans(text, word):
    """Match a literal name, including model punctuation, next to Han text."""
    def joined(side):
        # Do not interpret a prefix/suffix of a part number as its own name.
        return re.match(r'[+/-]|\.*[a-z0-9_]', side)
    start = 0
    while word and (i := text.find(word, start)) != -1:
        end = start = i + len(word)
        if word[0].isascii() and joined(text[max(0, i-4):i][::-1]):
            continue
        if word[-1].isascii() and joined(text[end:end+4]):
            continue
        yield i, end


def _contains(text, word):
    return next(_spans(text, word), None) is not None


def _mark(text, name, token):
    pieces = []
    last = 0
    for start, end in _spans(text, name):
        pieces.extend((text[last:start], token))
        last = end
    return _fold(' '.join([*pieces, text[last:]])) if pieces else ''


def _match(row, fields, query, name, target, local_terms):
    # Use a fresh literal token, so a glossary can translate the qualifiers
    # but cannot substitute its own synonym for the actual project entity.
    token = 'ws0'
    while token in query or any(token in field for field in fields):
        token += token
    marked = _mark(query, name, token)
    title, body = (_mark(field, target, token) for field in fields)
    if not (title or body):
        return False
    if any(_contains(field, marked) for field in (title, body)):
        return True
    if not local_terms:
        return False
    candidate = dict(row, title=title, body=body)
    # A single rewritten row cannot establish that the full search was empty.
    if lexicon.candidates(marked, {row['id']: candidate}, supplemental=False):
        return True
    # A trailing status is not a second object. Keep counterevidence as a
    # lead, without modifying the original wording shown to the reviewer.
    def clauses(field):
        return re.sub(r'(?=尚未|仍未|并未|尚待|(?:已|未)?(?:完成|通过|结束|执行完毕)(?:$|[。！；，]))', '\n', field)
    split = dict(candidate, title=clauses(title), body=clauses(body))
    return split != candidate and bool(lexicon.candidates(marked, {row['id']: split}, supplemental=False))


def _visible_basis(fact, row):
    proof = fact['evidence']
    quote = proof['quote']
    if not row or row['p'] != fact['project'] or fact['status'] != 'Confirmed':
        return False
    return any(visible_quote(row[field], quote) and _contains(_fold(row[field]), _fold(quote))
               for field in ('title', 'body'))


def qualified(timeline, visible, query, when, local_terms):
    """None defers to ordinary search. An empty list is a definitive miss."""
    query = _fold(query).removesuffix('?').rstrip()
    if not query or len(query) > 80 or re.search(
            r'什么|多少|哪些|如何|为何|是否|怎么|谁|\b(?:what|how|why|when|where|who)\b', query):
        return None
    rows = {k:r for k,r in visible.items() if r['day'] <= when}
    graph = defaultdict(dict)
    names = defaultdict(set)
    for fact in timeline:
        if fact['predicate'] != 'alias':
            continue
        a, b = _fold(fact['subject']), _fold(fact['object'])
        proof = fact['evidence']
        basis = rows.get(proof['note'])
        if a == b or not _visible_basis(fact, basis):
            continue
        quote = _fold(proof['quote'])
        project = fact['project']
        names[project].update(name for name in (a,b) if _contains(quote, name))
        # An exposed name can narrow a search, but only two names in the
        # same visible sentence may supply a replacement.
        if not any(_contains(part, a) and _contains(part, b)
                   for part in re.split(r'[。！？!?;；\r\n]|\.\s', quote)):
            continue
        for source, target in ((a,b), (b,a)):
            edges = graph[project, source]
            edges[target] = max(edges.get(target, ()), (basis['day'], proof['note'], fact['id'], proof['version']))
    # A qualifier in one project may itself be an alias in another.
    mentions = {project: [name for name in terms for _ in _spans(query, name)]
                for project, terms in names.items() if query not in terms}
    # Block an older loose match on an identifier prefix, without hijacking
    # ordinary words that happen to contain an abbreviation.
    if not any(mentions.values()) and not any(contains(query, name)
            for project in mentions for name in names[project]):
        return None
    if '[excluded]' in query or re.search(r'[。！？!?;；\r\n]|\.\s', query):
        return []
    hits = []
    for row in rows.values():
        fields = tuple(_fold(row[f].replace('[excluded]', '\n')) for f in ('title','body'))
        if any(_contains(text, query) for text in fields):
            hits.append(('lexical', row, {}))
            continue
        project = row['p']
        local = mentions.get(project, ())
        if len(local) != 1:
            continue
        name = local[0]
        links = graph[project, name]
        if len(links) != 1:
            continue
        target, (_, note, fact_id, version) = next(iter(links.items()))
        if len(graph[project, target]) != 1:
            continue
        if _match(row, fields, query, name, name, local_terms):
            hits.append(('glossary', row, {}))
        elif _match(row, fields, query, name, target, local_terms):
            hits.append(('aliasLead', row, dict(aliasBasis=dict(note=note, fact=fact_id, version=version))))
    hits.sort(key=lambda hit:(hit[0]=='lexical', hit[1]['day'], hit[1]['id']), reverse=True)
    ranks = defaultdict(int)
    result = []
    for channel, row, extra in hits:
        ranks[channel] += 1
        result.append(dict(row, ranks={channel:ranks[channel]}, **extra))
    return result

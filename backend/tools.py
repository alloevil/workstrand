"""Non-mutating query and proposal contract shared by SDK, CLI, MCP and the Hermes worker."""
from dataclasses import replace
from datetime import date
import threading
import time

from . import facts, work_memory as wm, memory_engine as mem

# A short string describes a single text input. Complex arguments use JSON Schema.
TEXT = dict(type='string', minLength=1, maxLength=160)
QUOTE = dict(TEXT, maxLength=600)
CHANGE = dict(id=TEXT,changes=dict(type='array',minItems=1,maxItems=32,items=dict(type='object')))
PROPOSALS = {
    'journal.append': ('journal_append', dict(day=TEXT,title=TEXT,body=dict(TEXT,maxLength=14000)),
                       'Prepare a journal entry for review. No write.'),
    'fact.propose': ('fact_propose', CHANGE, 'Preview facts with subject, predicate, object, valid_from and quote.'),
    'fact.correct': ('fact_correct', CHANGE, 'Preview replacement or withdrawal with reason.'),
    'entity.merge': ('entity_merge', dict(id=TEXT,canonical=TEXT,alias=TEXT,quote=QUOTE,day=TEXT),
                     'Suggest a project-specific alias using a quotation.'),
    'wiki.propose': ('wiki_propose', dict(id=TEXT,quote=QUOTE,text=dict(TEXT,maxLength=1600)),
                     'Prepare a Wiki paragraph with a source for human review.'),
}
TOOLS = {
    **PROPOSALS,
    'evidence.verify': ('evidence_verify', dict(id=TEXT,quote=QUOTE), 'Locate a unique verbatim span. Does not verify meaning.'),
    'memory.search': ('look_up', 'query', 'Search scoped originals by short keywords or local technical terms. Related and glossary leads are for navigation only. Check original wording, status and date. Retry with a synonym only if budget remains. Use the returned citation object.'),
    'evidence.get': ('open_record', 'id', 'Expand one visible original by exact record ID when an excerpt is truncated. A missing or out-of-scope ID returns empty.'),
    'task.list': ('tasks', '', 'Inspect personal work and external waits. Read workStates and closed. Received does not mean accepted.'),
    'wiki.sources': ('wiki', 'query', 'Locate original journal sources for a topic. Wiki pages are leads only. Cite an original, never a generated summary.'),
    'revision.history': ('revision_history', 'id', 'Inspect revision times and lineage of a scoped note.'),
    'timeline.query': ('timeline_query', '', 'Read registered facts effective in this snapshot. Report all Disputed alternatives. Empty does not prove absence, use look_up for unregistered originals.'),
    'decision.history': ('decision_history', '', 'Trace confirmed changes through replaces pointers to earlier journal IDs. Report both sides of conflicts. Never infer a winner or cite a fact ID.'),
    'relation.traverse': ('relation_traverse', 'entity', 'Show active downstream paths and their validity interval in one project. Cite each source along the path.'),
    'entity.resolve': ('entity_resolve', 'query', 'Find names and aliases. If ambiguous, present candidates with sources and request clarification. Never merge on spelling.'),
    'state.compare': ('state_compare', 'day', 'Compare against an earlier YYYY-MM-DD in the same scope.'),
}
NAMES = {v[0]: key for key, v in TOOLS.items()}
SCOPE_FIELDS = {'rev','project','ids','start','end','validOn','knownAt'}
ORIGINAL_LOOKUP = 'look_up_original'
LOOKUP_MORE = 'look_up_more'
SAG_SEARCH = 'sag_search'
SAG_REPAIR = 'sag_repair'


CHECK_EVIDENCE = 'check_evidence'
PHASES = {'entity_resolve':'bind', ORIGINAL_LOOKUP:'bind', CHECK_EVIDENCE:'challenge', SAG_REPAIR:'repair',
          'open_record':'expand', 'revision_history':'temporal', 'state_compare':'temporal',
          'timeline_query':'temporal', 'decision_history':'temporal', 'evidence_verify':'challenge'}

# Fixed server projections and direct ID expansion do not perform model-authored
# discovery. None of them can confirm a previously discovered candidate.
_DIRECT_READS = {'task.list','timeline.query','decision.history','state.compare',
                 'revision.history','evidence.get','evidence.verify'}


def _question_key(text):
    # Ignore a single sentence terminator, preserving internal punctuation.
    value = ' '.join(text.casefold().split())
    return value[:-1].rstrip() if value.endswith(('?', '？', '。')) else value


class DuplicateRead(ValueError):
    """The same scoped read has already run in this answer turn."""


def check_evidence_schema():
    return dict(name=CHECK_EVIDENCE,
                description=('Check an already read journal ID against the original question, competing '
                             'objects and disputed facts. Read issues and omitted. Expand clipped originals '
                             'with open_record. Do not choose a winner among conflicting records.'),
                parameters=dict(type='object',properties=dict(id=TEXT),required=['id'],additionalProperties=False))


def sag_search_schema():
    """Private to the single retry after an empty SAG search."""
    return dict(name=SAG_SEARCH, description='Try one alternative short search phrase.',
                parameters=dict(type='object', properties=dict(query=dict(TEXT)),
                                required=['query'], additionalProperties=False))


def sag_repair_schema():
    """Private to a shared hint turn. Availability depends on the first local response."""
    return dict(sag_search_schema(), name=SAG_REPAIR,
                description=('Only immediately after look_up reports searchReceipt.canRepair, '
                             'try one different short synonym or translation of the question. '
                             'Use the untrusted hint only for another local look_up.'))


def _repair_key(text):
    return ' '.join(text.casefold().split()).rstrip(' .?？。!！')


def sag_search_query(args, original):
    if not isinstance(args, dict) or set(args) != {'query'}:
        raise ValueError('Expected one search phrase')
    query = facts.required(args['query'], 160).strip()
    if ' '.join(query.casefold().split()) == ' '.join(original.casefold().split()):
        raise ValueError('Expected a different search phrase')
    return query


def original_lookup_schema():
    """A request-local Agent capability, never part of the public core tool set."""
    return dict(name=ORIGINAL_LOOKUP,
                description=('Search the exact original question bound by the server. '
                             'Use it to compare shared SAG-guided candidates with an independent '
                             'search. Even a same-ID match remains a candidate for user selection.'),
                parameters=dict(type='object',properties={},required=[],additionalProperties=False))


def lookup_more_schema():
    return dict(name=LOOKUP_MORE,
                description=('Only after searchReceipt.canExplore. Spend the second local search on '
                             'ranked candidates outside the first batch. Keep the original subject, '
                             'reuse or translate short terms. These leads do not authorize an answer.'),
                parameters=dict(type='object', properties=dict(query=dict(TEXT, maxLength=300)),
                                required=['query'], additionalProperties=False))


def packet(name,value,remaining):
    """Serialize the query result only at the Hermes transport boundary."""
    if name == SAG_SEARCH:
        return dict(contract='ws.hint.v1', status='hint', matched=value['matched'] is True, remaining=0)
    result=dict(contract='ws.read.v1',remaining=remaining,records=[])
    if name == SAG_REPAIR:
        return dict(result, hint=value['hint'], status='hint' if value['hint'] else 'empty')
    if isinstance(value,dict):
        result.update(value)
        found=bool(value.get('items',value.get('verified',value)))
    else:
        field='records' if name in (ORIGINAL_LOOKUP,LOOKUP_MORE,'look_up','open_record','wiki','tasks','decision_history') else 'items'
        result[field]=value
        found=bool(value)
    # Echo only facts already exposed with their original text by session.offer.
    # Do not create independent citation authority or make any extra reads.
    labels={'owner':'负责人','phase':'阶段','decision':'决定','task':'任务','risk':'风险'}
    evidence=[]
    for row in result['records']:
        if isinstance(row.get('ranks'), dict) and 'answerType' in row['ranks']:
            continue
        for fact in row.get('effectiveFacts',[]):
            key=labels.get(fact['predicate'],fact['predicate'])
            ref=row.get('citation') or dict(id=row['id'],quote=fact['quote'])
            evidence.append(dict(subject=fact['subject'],value={key:fact['object']},
                                 status=fact['status'],effectiveFrom=fact['valid_from'],
                                 quotation=fact['quote'],ref=ref))
    if evidence:
        result['evidence']=evidence
    result['status']='ok' if found else 'empty'
    return result


def _lead_caution(records):
    from .intelligence import _evidence_lead, _valid_ranks
    indirect = glossary = secondary = typed = False
    for row in records:
        ranks = row.get('ranks', {})
        if _valid_ranks(ranks) and 'answerType' in ranks:
            typed = True
        elif _valid_ranks(ranks) and wm.navigation_only(row):
            glossary = True
        elif _evidence_lead(row):
            indirect = True
        elif 'related' in ranks:
            secondary = True
    warnings = []
    if indirect:
        warnings.append('Indirect leads are for navigation only.')
    if glossary:
        warnings.append('Glossary and alias leads are for navigation only. The alias basis is not a citation.')
    if warnings:
        warnings.append('Quote the complete original body (title if empty) verbatim '
                        'as both text and evidence. Never infer an outcome.')
    if typed:
        warnings.append('An answer type match only suggests a possible value. Check the subject and '
                        'competing originals. Never cite answerType records, even verbatim.')
    if secondary:
        warnings.append('On a mixed hit, the related rank is secondary. Check the direct evidence.')
    return ' '.join(warnings)


def schemas():
    for name, param, description in TOOLS.values():
        fields = param if isinstance(param,dict) else {param: dict(type='string', minLength=1, maxLength=300)} if param else {}
        yield dict(name=name, description=description, parameters=dict(
            type='object', properties=fields, required=list(fields), additionalProperties=False))


def argument(tool, args):
    if not isinstance(tool, str) or tool not in TOOLS or not isinstance(args, dict):
        raise ValueError('Unknown tool')
    key = TOOLS[tool][1]
    if isinstance(key,dict):
        if set(args)!=set(key):
            raise ValueError('Unexpected tool arguments')
        for field,spec in key.items():
            if spec['type']=='string':
                facts.required(args[field], spec['maxLength'])
            elif (not isinstance(args[field],list) or not 1<=len(args[field])<=32
                  or any(not isinstance(x,dict) for x in args[field])):
                raise ValueError('Invalid changes')
        return args
    if set(args) != ({key} if key else set()):
        raise ValueError('Unexpected tool arguments')
    return facts.required(args[key], 300).strip() if key else ''


def verify(s, args):
    key = args['id']
    if key in s.visible and not s.notes[key].get('wiki'):
        try:
            anchor = facts.evidence(s.notes[key], args['quote'], s.visible[key])
            # Backfilled views can contain a projection rather than the original body.
            for fact in s.notes[key].get('factLog',[]):
                if fact['evidence']['quote']==args['quote']:
                    anchor=fact['evidence']
                    break
            return dict(verified=True, evidence=anchor)
        except ValueError:
            pass
    return dict(verified=False)


def proposal(s, tool, args):
    project = s.scope.project
    if not project or not s.scope.full_project:
        raise ValueError('Choose a complete current project')
    result = dict(project=project,rev=s.rev,committed=False)
    if tool=='journal.append':
        facts.day(args['day'])
        return dict(result,proposal=dict(args,p=project))
    if tool=='wiki.propose':
        proof = verify(s,args)
        if not proof['verified']:
            raise ValueError('Invalid quotation')
        return dict(result,proposal=dict(text=args['text'],refs=[dict(id=args['id'],quote=args['quote'])],
                                          evidence=proof['evidence'],status='Proposed'))
    if tool=='entity.merge':
        if args['canonical']==args['alias']:
            raise ValueError('Expected distinct names')
        changes = [dict(subject=args['canonical'],predicate='alias',object=args['alias'],
                        valid_from=args['day'],quote=args['quote'])]
    else:
        changes = args['changes']
        if any(('retract' in x or 'replaces' in x)!=(tool=='fact.correct') for x in changes):
            raise ValueError('Wrong proposal type')
    request = dict(project=project,id=args['id'],rev=s.rev,changes=changes)
    preview = facts.apply(s.server,request)
    if preview is None:
        raise ValueError('Workspace changed')
    return dict(preview,proposal=request)


class Reader:
    """The caller binds the scope. Model arguments can only narrow it."""
    def __init__(self, session, semantic=False, *, original_query=None, question=None):
        self.session = session
        self.semantic = semantic
        self.original_query = original_query if getattr(session,'external',None) else None
        self.original_used = False
        self.answer_turn = question is not None
        self._repair_probe = None
        self._first_batch = frozenset()
        self._question = None
        self.remaining = wm.READ_LIMIT
        if self.answer_turn:
            session.answer_evidence = wm.AnswerEvidence(session,question)
            if session.external:
                self._repair_question = _repair_key(question)
            else:
                # The 300-character lookup limit never authorizes a prefix of
                # a longer question, even if only the terminator was dropped.
                self._question = _question_key(question) if len(question)<=300 else ''
                self._question_terms = set(mem.query_tokens(question)[:64])
                # Only the outer request can preload selected originals. A
                # scope ID filter by itself does not grant the model this right.
                self._preloaded_sources = set(session.used)
                self._confirmed_ranks = {}
                session.query_candidates = set()
                session.query_confirmed = set()
            self.remaining = wm.ANSWER_READ_LIMIT - int(getattr(session,'sag_retried',False))
            self.attempts = self.remaining + 2
            self.seen = set()
        self.lock = threading.RLock()
        self.context_sent = False
        if getattr(session,'external',None):
            # Model-supplied lookup text may be derived from shared SAG data.
            # Keep those hits visible for audit, but do not treat them as bound
            # to the user's question. A server-held query match is diagnostic;
            # only an explicit later ID-scoped request authorizes normal review.
            session.sag_candidates = set()
            session.original_matches = set()
            session.external_turn_sources = set()

    def _repair_available(self):
        session = self.session
        return (self.answer_turn and bool(session.external) and not session.used
                and session.scope.full_project and session.scope.project is None
                and not getattr(session, 'sag_retried', False)
                and callable(getattr(session, 'sag_repair', None)))

    def _search_receipt(self, call, rows, args):
        from .intelligence import _evidence_lead, _valid_ranks
        # Count only this lookup. A prior expansion or adjacent context is not a ranked hit.
        ranked = [r for r in rows if not self.session.notes[r['id']].get('wiki')
                  and r.get('ranks') and _valid_ranks(r['ranks'])]
        slots = min(self.remaining, self.attempts)
        local = 2 - sum(tool == 'memory.search' for tool, _ in self.seen)
        can_explore = (call['tool'] == 'memory.search' and local == 1 and slots > 0 and len(ranked) == 6
                       and not any('answerType' in row['ranks'] for row in ranked))
        if can_explore:
            self._first_batch = frozenset(r['id'] for r in ranked)
        if not self.session.external and not (can_explore or call.get('explore')):
            return
        can_repair = (call['tool'] == 'memory.search' and not rows and len(self.session.audit) == 1
                      and slots >= 2 and self._repair_available())
        if can_repair:
            self._repair_probe = _repair_key(args['query'])
        receipt = dict(canRepair=can_repair, rankedOriginals=len(ranked),
                       navigationOnly=sum(map(_evidence_lead, ranked)), localRemaining=min(local, slots))
        if self.session.external or call.get('explore'):
            receipt['candidateOnly'] = True
        if can_explore:
            receipt['canExplore'] = True
        call['searchReceipt'] = receipt

    def _repair_sag(self, args, call):
        # Even an intervening empty tool can have shown metadata. The audit includes
        # this attempt, so a malformed or failed second call also closes the window.
        if (self._repair_probe is None or len(self.session.audit) != 2
                or not self.remaining or not self.attempts or not self._repair_available()):
            call['denied'] = 'repair_unavailable'
            raise ValueError('SAG repair unavailable')
        query = sag_search_query(args, self._repair_question)
        if (not query.isprintable() or not any(c.isalnum() for c in query)
                or _repair_key(query) in (self._repair_question, self._repair_probe)):
            raise ValueError('Expected a different search phrase')
        self.session.sag_retried = True
        hint = self.session.sag_repair(query)
        call['valid'] = True
        return dict(hint=hint)

    def _record_external_sources(self):
        """Gate every local journal original exposed during a shared SAG turn."""
        session = self.session
        if not getattr(session,'external',None):
            return
        current = {key for key in session.used if not session.notes[key].get('wiki')}
        new = current - session.external_turn_sources
        session.external_turn_sources.update(current)
        if new and getattr(self,'_current_call',None) is not None:
            prior = self._current_call.get('candidateSources',[])
            self._current_call['candidateSources'] = sorted(set(prior) | new)

    def _record_candidates(self, call, ids):
        self.session.query_candidates.update(ids)
        call['candidateSources'] = sorted(set(call.get('candidateSources',())) | set(ids))

    def _navigation_sources(self, value):
        """Count visible journal references in returned metadata, without opening them."""
        def references(item, field=''):
            if isinstance(item, dict):
                for name,child in item.items():
                    yield from references(child,name)
            elif isinstance(item,list):
                for child in item:
                    yield from references(child,field)
            elif field in ('id','note','source','sources') and isinstance(item,str):
                yield item
        return {k for k in references(value) if k in self.session.visible
                and k not in self._preloaded_sources and not self.session.notes[k].get('wiki')}

    def _direct_hit(self, row):
        from .intelligence import _evidence_lead
        ranks = row.get('ranks')
        if not ranks or _evidence_lead(row):
            return False
        # Check the complete masked projection even if the matching tail still
        # needs expansion before it can be cited. Exclude project metadata.
        visible = self.session.visible[row['id']]
        terms = self._question_terms.difference(mem.tokens(visible['p']))
        if not terms:
            return False
        return ('terminology' in ranks or
                ('lexical' in ranks and not terms.isdisjoint(mem.visible_tokens(dict(visible,p='')))))

    def _record_lookup(self, call, query, rows):
        """Only an actual hit on the server-held question can bind a discovered source."""
        from .intelligence import _evidence_lead, _valid_ranks
        original = not call.get('explore') and bool(self._question) and _question_key(query) == self._question
        call['queryOrigin'] = 'original' if original else 'repair'
        candidates, confirmed = set(), set()
        for row in rows:
            # A definition is a navigation pointer, never a direct hit by association.
            candidates.update(self._navigation_sources(row.get('aliasBasis')))
            key = row['id']
            if key in self._preloaded_sources or self.session.notes[key].get('wiki'):
                continue
            if original and self._direct_hit(row):
                confirmed.add(key)
                self._confirmed_ranks[key] = dict(row['ranks'])
            if key in self._confirmed_ranks:
                # Pin only the original direct ranks. Preserve any earlier
                # expansion and never transfer an alias basis to a direct hit.
                with self.session.lock:
                    retained = dict(self.session.used[key], ranks=dict(self._confirmed_ranks[key]))
                    retained.pop('aliasBasis',None)
                    self.session.used[key] = retained
            # Preserve verbatim-only weak hits, except value hints which never bind a subject.
            # Never clear an earlier candidate just because it reappears here.
            if (original and _valid_ranks(row.get('ranks')) and 'answerType' not in row['ranks']
                    and _evidence_lead(row) and _evidence_lead(self.session.used[key])):
                continue
            candidates.add(key)
        self._record_candidates(call,candidates)
        self.session.query_confirmed.update(confirmed)
        call['confirmedSources'] = sorted(confirmed)

    def _context(self, name):
        """Bounded adjacent originals in an explicitly selected project, never a wider search."""
        session = self.session
        if (self.context_sent or not session.scope.project or name not in ('look_up','timeline_query','tasks')
                or not 1 <= len(session.visible) <= 6):
            return []
        rows = [r for k,r in session.visible.items() if k not in session.used
                and r.get('p') == session.scope.project and r['day'] <= session.when
                and not session.notes[k].get('wiki')]
        if not rows or len(mem.wire(rows)) > 6000:
            return []
        self.context_sent = True
        extras = session.offer(rows, 'Project snapshot')
        self._current_call['contextSources'] = [r['id'] for r in extras]
        if self._question is not None:
            self._record_candidates(self._current_call,self._current_call['contextSources'])
        return extras

    def respond(self, name, args):
        with self.lock:
            return self._respond(name,args)

    def _respond(self, name, args):
        """Hermes wire response. Direct SDK callers keep exception semantics."""
        try:
            value = self.invoke(name, args)
        except wm.ReadLimitError:
            result = dict(status='limit', error='read_limit', records=[],
                          instruction='Return final JSON using only earlier evidence.')
        except DuplicateRead:
            result = dict(status='duplicate',error='duplicate_read',records=[],
                          instruction='Use the previous result or check a different dimension.')
        except ValueError:
            result = dict(status='invalid', error='invalid_arguments',records=[])
        except (OSError,TimeoutError):
            result = dict(status='unavailable',error='service_unavailable',records=[])
        else:
            result = packet(name, value, self.remaining)
            if 'searchReceipt' in self._current_call:
                result['searchReceipt'] = dict(self._current_call['searchReceipt'])
            caution = _lead_caution(result['records'])
            if caution:
                result['caution'] = caution
            # Adjacent records must not undo a qualified or filtered lookup.
            restricted = name in (ORIGINAL_LOOKUP,'look_up') and any(
                marker in self._lookup_step for marker in (wm.QUALIFIED, wm.FILTERED_GLOSSARY))
            extras = [] if restricted else self._context(name)
            if extras:
                result['contextRecords'] = extras
            if name == 'evidence_verify' and not value['verified']:
                result['status'] = 'blocked'
        if name == 'timeline_query' and result['status'] in ('ok','empty'):
            result['invalidations'] = self.session.invalidations[:24]
        self._record_external_sources()
        scope = self.session.scope
        return dict(result, contract='ws.read.v1', remaining=self.remaining,
                    scope=dict(rev=self.session.rev, project=scope.project,
                               validOn=scope.valid_on, knownAt=scope.known_at))

    def invoke(self, name, args):
        with self.lock:
            tool = 'memory.original' if name == ORIGINAL_LOOKUP else NAMES.get(name)
            if self.answer_turn and name == CHECK_EVIDENCE:
                tool = 'evidence.check'
            if self.answer_turn and name == SAG_REPAIR:
                tool = 'sag.repair'
            call = dict(tool=tool or 'unknown',valid=False,sources=[])
            if self.answer_turn and name == LOOKUP_MORE:
                call['tool'] = tool = 'memory.search'
                call['explore'] = True
            self.session.audit.append(call)
            self._current_call = call
            start = time.monotonic()
            try:
                if not self.remaining:
                    call['denied'] = 'read_limit'
                    raise wm.ReadLimitError('Tool budget exhausted')
                self.remaining -= 1
                if self.answer_turn:
                    self.attempts -= 1
                    if tool == 'sag.repair':
                        return self._repair_sag(args, call)
                    if tool != 'memory.original':
                        self._authorize(tool,args,call)
                if self._question is None or tool in _DIRECT_READS or tool in ('memory.search','memory.original'):
                    return self._read(name,tool,args,call)
                # New discovery tools default to candidate-only. An existing
                # source checked for rivals keeps its prior binding.
                before = set(self.session.used)
                result = self._read(name,tool,args,call)
                new = {k for k in self.session.used if k not in before and not self.session.notes[k].get('wiki')}
                new.update(self._navigation_sources(result) - before)
                self._record_candidates(call,new)
                return result
            finally:
                if self.answer_turn:
                    if not self.attempts and self.remaining:
                        self.remaining = 0
                        call['stopReason'] = 'attempt_limit'
                    call.setdefault('phase',PHASES.get(name,'discover'))
                    call.update(ordinal=len(self.session.audit),
                                remaining=self.remaining,elapsedMs=int((time.monotonic()-start)*1000))

    def _authorize(self, tool, args, call):
        # Normalize validated search arguments only. Keep quotes and IDs exact.
        if tool == 'evidence.check':
            if not isinstance(args,dict) or set(args)!={'id'}:
                raise ValueError('Expected a record ID')
            value = facts.required(args['id'])
        else:
            value = argument(tool,args)
        key = value['id'] if tool=='evidence.verify' else value
        if (tool=='evidence.check' or (tool=='evidence.get' and not self.session.external)
                or (self.session.external and tool in ('revision.history','evidence.verify'))):
            if key not in self.session.used or self.session.notes[key].get('wiki'):
                call['denied'] = 'unseen'
                raise ValueError('Expected a visible original')
        if tool in ('memory.search','entity.resolve','wiki.sources'):
            value = ' '.join(value.casefold().split())
        # A denied open is not an expansion. A subsequent lookup can grant
        # access to the ID, and opening it changes what can be challenged.
        if tool == 'evidence.get' and self.session.external:
            value = (key,key in self.session.used)
        if tool == 'evidence.check':
            value = (key,self.session.used[key].get('truncated',False))
        if call.get('explore'):
            if not self._first_batch:
                call['denied'] = 'exploration_unavailable'
                raise ValueError('Expected a full first search')
            # A different result window may reuse the same query, but consumes
            # the same second-search slot as an ordinary reformulation.
            value = [LOOKUP_MORE, value]
        signature = (tool,mem.wire(value))
        if signature in self.seen:
            self.remaining += 1
            call['denied'] = 'duplicate'
            raise DuplicateRead('Duplicate read')
        if tool == 'memory.search':
            searches = sum(previous==tool for previous,_ in self.seen)
            if searches:
                call['phase'] = 'repair'
            if searches>=2:
                call['denied'] = 'repair_limit'
                raise ValueError('Already tried a second search')
        self.seen.add(signature)

    def _read(self, name, tool, args, call):
        if tool == 'evidence.check':
            result = self.session.answer_evidence.challenge(args['id'])
            call['sources'] = sorted(r['id'] for r in result['records'])
            call['issues'] = result['issues']
        elif tool == 'memory.original':
            if not self.original_query or self.original_used:
                call['denied'] = 'one_time'
                raise ValueError('Original lookup unavailable')
            # Claim the capability before validating or searching. A failed,
            # malformed or unavailable lookup must not resend the question.
            self.original_used = True
            call['queryOrigin'] = 'original'
            if args != {}:
                raise ValueError('Unexpected tool arguments')
            result, self._lookup_step = self.session.lookup_with_step(
                self.original_query, True, 6)
        elif call.get('explore'):
            # A rewrite can suggest search words, never the kind of answer to look for.
            restricted = any(marker in self._lookup_step for marker in (wm.QUALIFIED, wm.FILTERED_GLOSSARY))
            question = None if restricted else self._question
            result, self._lookup_step = self.session.lookup_more(
                args['query'].strip(), self._first_batch, question=question)
            self.session.explored_sources = [row['id'] for row in result]
        else:
            result = self.run(tool, args)
        call['valid']=True
        if isinstance(result,list):
            call['sources']=sorted({r['id'] for r in result if r.get('id') in self.session.visible})
            if self.answer_turn and tool in ('memory.search','memory.original'):
                self._search_receipt(call,result,args)
            if getattr(self.session,'external',None):
                if tool == 'memory.search':
                    call['queryOrigin'] = 'external_hint'
                    call['candidateSources'] = list(call['sources'])
                    self.session.sag_candidates.update(call['sources'])
                elif tool == 'memory.original':
                    call['confirmedSources'] = list(call['sources'])
                    self.session.original_matches.update(call['sources'])
            elif self._question is not None and tool == 'memory.search':
                self._record_lookup(call,args['query'],result)
        if name == 'state_compare':
            for side in ('added','removed'):
                if len(result[side])>24:
                    result[side+'_omitted']=len(result[side])-24
                    result[side]=result[side][:24]
        counts = {}
        if isinstance(result,list) and len(result)>24:
            counts=dict(total=len(result),omitted=len(result)-24)
            result=result[:24]
            self.session.steps[-1]['omitted']=counts['omitted']
        if name in ('timeline_query', 'relation_traverse', 'entity_resolve'):
            if name=='entity_resolve':
                ids=[k for r in result for k in r['sources']]
            elif name=='timeline_query':
                ids=[r['evidence']['note'] for r in result]
            else:
                ids=[ref['note'] for row in result for ref in row['sources']]
            sources = self.session.offer([self.session.visible[k] for k in dict.fromkeys(ids)][:6], 'sources')
            call['sources']=[item['id'] for item in sources]
            return dict(items=result, records=sources, **counts)
        return dict(items=result,**counts) if counts else result

    def run(self, tool, args):
        import workstrand
        value = argument(tool, args)
        s = self.session
        when = getattr(s,'when',None) or s.scope.valid_on or date.today().isoformat()
        if tool in PROPOSALS or tool == 'evidence.verify':
            result = proposal(s,tool,value) if tool in PROPOSALS else verify(s,value)
            s.steps.append(dict(tool=tool,count=int(result.get('verified',True))))
            return result
        if tool == 'memory.search':
            rows, self._lookup_step = s.lookup_with_step(value, self.semantic, 6)
            return rows
        if tool == 'evidence.get':
            return s.open(value)
        if tool == 'task.list':
            return s.tasks()
        if tool == 'wiki.sources':
            return s.wiki(value)
        if tool == 'decision.history':
            return s.decisions()
        if tool == 'state.compare':
            if facts.day(value) > min(s.days.values(), default=when) or value < s.scope.start:
                raise ValueError('Outside effective time')
            # Apply the same decision-link and quotation masks on both sides.
            before = wm.EvidenceSession(s.server, replace(s.scope, valid_on=value), s.rev,
                                        source_days=None if s.scope.valid_on else s.days)
            left = {f['id']:f for f in before.timeline()}
            right = {f['id']:f for f in s.timeline()}
            # Historical facts are not citation authority for today's snapshot.
            result = dict(added=[x for k,x in right.items() if k not in left],
                          removed=[x for k,x in left.items() if k not in right])
            s.steps.append(dict(tool=tool, count=len(result['added'])+len(result['removed'])))
            return result
        if tool == 'revision.history':
            rows = s.revisions(value)
        elif tool == 'timeline.query':
            rows = s.timeline()

        elif tool == 'entity.resolve':
            rows = s.resolve(value)
            if self.answer_turn:
                names = {}
                for row in rows:
                    for word in [row['name'],*row['aliases']]:
                        names.setdefault(word.casefold(),set()).add(row['id'])
                for row in rows:
                    if any(len(names[w.casefold()])>1 for w in [row['name'],*row['aliases']]):
                        row['ambiguous'] = True
        elif tool == 'relation.traverse':
            if not s.scope.project:
                raise ValueError('Select one project for dependency traversal')
            report = workstrand.analyze_snapshot(s.rows, s.scope.project, when, changed=value,
                                        extension=s.server.cfg.get('ONTOLOGY_EXTENSION'))
            rows = [dict(kind='dependency',entity=path['entity'],
                         valid_from=max(report['edges'][i]['start'] for i in path['via']),
                         valid_to=min((report['edges'][i]['end'] for i in path['via']
                                       if report['edges'][i]['end']),default=''),
                         sources=[report['edges'][i]['source'] for i in path['via']])
                    for path in report['affected']]
        else:
            raise ValueError('Unknown tool')
        s.steps.append(dict(tool=tool, count=len(rows)))
        return rows


def dispatch(server, d):
    if not isinstance(d, dict) or d.keys() - {'tool','args','scope','semantic'}:
        raise ValueError('Invalid request')
    scope = d.get('scope', {})
    if (not isinstance(scope, dict) or scope.keys() - SCOPE_FIELDS
            or ('rev' in scope and type(scope['rev']) is not int)
            or type(d.get('semantic', False)) is not bool):
        raise ValueError('Invalid scope')
    session = wm.EvidenceSession(server, wm.Scope.parse(scope), scope.get('rev'))
    value = Reader(session, d.get('semantic',False)).run(d.get('tool'), d.get('args',{}))
    return dict(result=value, steps=session.steps, rev=session.rev, invalidations=session.invalidations)

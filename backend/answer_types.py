"""Offline answer-shape hints. A matching shape says nothing about authority."""

import re
from unicodedata import normalize

from . import lexicon, qualifications


# Topic overlap is a tie-breaker, never a reason to trust a candidate.
FUNCTION_WORDS = frozenset((
    "a an the of for in to at from on by with each per is are was were be been being "
    "what which who when how many much often frequently long soon do did does can may "
    "could would will must should shall we they it you our i this that"
).split())


_WORD = (
    r"(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
    r"thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|"
    r"thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|million|half)"
)
_NUM = (
    r"(?<![a-z0-9_])(?:\d{1,12}(?:,\d{3}){0,3}(?:\.\d{1,6})?|"
    r"[零〇一二两三四五六七八九十百千万亿半]{1,15}|"
    rf"{_WORD}(?:[- ](?:and )?{_WORD}){{0,5}}(?![a-z]))"
)
_ZH_UNIT = r"(?:个?(?:工作日|自然日|日历日|小时|星期|季度|月)|分钟|秒钟?|天|日|周|年)"
_EN_UNIT = (
    r"(?:(?:(?:business|working|calendar|full|whole|consecutive|complete) )?"
    r"(?:seconds?|secs?|minutes?|mins?|hours?|hrs?|days?|weeks?|months?|quarters?|years?|h|d))(?![a-z])"
)
_UNIT = rf"(?:{_ZH_UNIT}|{_EN_UNIT})"
_CLASSIFIERS = "个位名人件份次项条张台本套家种组批轮笔页封枚块只支辆座门场部所篇单箱节堂课班趟册瓶包片串双对副排卷盒颗袋架间道扇艘户根"
_TIME_MARK = re.compile(r"[天日周月年时分秒季钟期]|[a-z0-9]")
_CALENDAR_MARK = re.compile(r"[点号明今后礼拜]|[a-z0-9]")
_COUNT_MARK = re.compile(rf"[{_CLASSIFIERS}]|[a-z0-9]|[零〇一二两三四五六七八九十百千万亿半](?:[.,!?。，]|$)")
_SPAN = re.compile(rf"{_NUM}[ -]?{_UNIT}")
_MONTH = (
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|"
    r"aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?"
)
_WEEKDAY = r"(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)"
_ZH_WEEKDAY = r"(?:周|星期|礼拜)[一二三四五六日天](?!次)"
_DATE = re.compile(
    rf"\b(?:{_MONTH} \d{{4}}|{_MONTH} \d{{1,2}}(?:st|nd|rd|th)?|\d{{1,2}}(?:st|nd|rd|th)? (?:of )?{_MONTH})(?:,? \d{{4}})?\b|"
    rf"\b(?:{_WEEKDAY}|today|tomorrow)\b|{_ZH_WEEKDAY}|"
    r"\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{4}|\d{1,2}/\d{1,2}|"
    r"\d{1,2}:\d{2}(?::\d{2})?(?: ?[ap]\.?m\.?)?|\d{1,2} ?[ap]\.?m\.?|"
    rf"\d{{4}}年|{_NUM}月{_NUM}[日号]|{_NUM}点(?:{_NUM}分|半)?|[今明后]天"
)

_QUESTIONS = (
    ("frequency", re.compile(
        r"多久.{0,8}(?:一次|几次|多少次)|多长时间.{0,5}一次|频率|多频繁|每.{0,6}(?:几次|多少次)|"
        r"\bhow (?:often|frequently)|\bfrequency\b|how many times.{0,22}\b(?:per|a|an|each|every|in)\b"
    )),
    ("calendar", re.compile(
        r"什么时候|何时|何日|哪一?[天日]|几[点月号]|哪一天|"
        r"^when\b|\b(?:which|what) (?:date|day|time)\b"
    )),
    ("deadline", re.compile(
        rf"时限|期限|截止|最迟|最晚|(?:最长|最多|至多|不超过) ?(?:多久|多长时间|(?:几|多少){_ZH_UNIT})|"
        r"(?:多久|多长时间|多少天|几天)(?:以?内|之内)|"
        r"\b(?:deadline|time limit|by when|how soon|within how|no later than)\b|"
        r"\b(?:maximum|max|longest) (?:time|duration|period|number of (?:hours|days|weeks))\b"
    )),
    ("duration", re.compile(
        rf"多久|多长时间|时长|耗时|用时|(?:多少|几){_ZH_UNIT}|"
        rf"\b(?:how long|how much time|duration)\b|how many {_EN_UNIT}"
    )),
    ("count", re.compile(
        rf"多少|数量|几[{_CLASSIFIERS}]|"
        r"\b(?:how many|number of|count|quantity)\b"
    )),
)
_UNSETTLED = re.compile(
    r"草稿|初稿|拟议|征求意见|尚?未生效|未获?批准|驳回|否决|已作废|"
    r"\b(?:draft|proposed|unapproved|rejected|pending approval|not (?:yet )?(?:effective|approved|in force))\b"
)
_IDENTIFIER = re.compile(
    r"(?:工号|编号|代号|编码|版本号?|(?<![a-z])(?:code|id|employee (?:id|number)|version|ver|v)(?![a-z])|#)"
    r"(?:是|为| is)?[\s:#.-]{0,6}[a-z0-9]+(?:[./_-][a-z0-9]+)*|"
    r"\b[a-z]+[-_]\d+[a-z0-9_-]*"
)
_RATE = re.compile(
    rf"\b(?:each|every) (?:other )?{_WEEKDAY}\b|每逢{_ZH_WEEKDAY}|"
    rf"(?:每隔?|隔) ?(?:{_NUM} ?)?{_ZH_UNIT}|{_NUM} ?{_ZH_UNIT} ?{_NUM} ?次|"
    rf"\b(?:every|each|per) (?:(?:{_NUM}|other) )?{_EN_UNIT}|"
    rf"(?:once|twice|{_NUM} times?) (?:a|an) {_EN_UNIT}|"
    r"\b(?:hourly|daily|weekly|monthly|quarterly|yearly|annually)\b"
)
_LIMIT = re.compile(
    r"最迟|最晚|最长|最多|至多|不超过|不得超过|时限|期限|截止|以内|之内|[天日周年月时分秒钟度]内|"
    r"\b(?:within|no later than|at most|up to|maximum|deadline|time limit|must not exceed)\b"
)
_CUTOFF = re.compile(r"最迟|最晚|截止|截至|不晚于|之前|[日号点分]前|(?:周|星期|礼拜)[一二三四五六日天]前|\b(?:by|before|until|deadline|due|no later than)\b")
_COUNT = re.compile(
    rf"{_NUM}(?: ?[{_CLASSIFIERS}]|"
    r" (?!is |are |of |to |and |in |at |on |for |per )[a-z]{2,}|(?=[.,](?!\d)|[!?。，]|$))"
)


def _clean(text):
    return " ".join(normalize("NFKC", text).casefold().split())


def intent(question: str) -> str:
    """Return the requested answer shape, or an empty string for no hint."""
    question = _clean(question)
    return next((kind for kind, pattern in _QUESTIONS if pattern.search(question)), "")


def measurement_hint(question):
    """Rank a measured value and a known attribute in the same visible clause."""
    if not re.search(r'多少|多大|多高|多厚|\b(?:what|how much|how high)\b', _clean(question)):
        return None
    topics = lexicon.topics(question)
    attributes = {key for key in topics if key[0] == 'attribute'}
    if len(attributes) != 1:
        return None

    def rank(text):
        best = 0
        for clause in re.split(r'[。;；，,!?！？\n]|\.(?=\s|$)', text):
            value = _clean(clause)
            if _UNSETTLED.search(value) or not re.search(
                    r'(?<![a-z0-9_.-])\d+(?:\.\d+)?\s*[a-z°%μ\u3400-\u9fff]', _IDENTIFIER.sub(' ',value)):
                continue
            matches = lexicon.topics(value) & topics
            if attributes <= matches:
                best = max(best, len(matches))
        return best
    return rank


def score(kind: str, text: str) -> int:
    """Return 2 for a direct match, 1 for a weaker temporal match, else 0."""
    if not kind:
        return 0
    text = _clean(text)
    if kind == "count" and not _COUNT_MARK.search(text):
        return 0
    if kind != "count" and not _TIME_MARK.search(text):
        if kind not in ("calendar", "deadline") or not _CALENDAR_MARK.search(text):
            return 0
    if _UNSETTLED.search(text):
        return 0
    text = _IDENTIFIER.sub(" ", text)
    if kind == "frequency":
        return 2 if _RATE.search(text) else 0
    cutoff = _CUTOFF.search(text) if kind in ("calendar", "deadline") else None
    text, dates = _DATE.subn(" ", text)
    if dates and kind in ("calendar", "deadline"):
        if cutoff:
            return 2
        if kind == "calendar":
            return 1
    text = re.sub(r"\d{1,4}(?:[./:-]\d{1,4}){2,3}", " ", text)
    # Consume recurring intervals before testing for standalone durations.
    text, rates = _RATE.subn(" ", text)
    if kind == "count":
        if rates:
            text = re.sub(rf"{_NUM} ?(?:次|times?\b)", " ", text)
        return 2 if _COUNT.search(_SPAN.sub(" ", text)) else 0
    if kind in ("duration", "deadline") and _SPAN.search(text):
        return 2 if bool(_LIMIT.search(text)) == (kind == "deadline") else 1
    if kind == "calendar" and _LIMIT.search(text) and _SPAN.search(text):
        return 1
    return 0


# Context-free matches are hints only. For a short explicit statement we can
# check whether the requested relation and its argument share the same clause.
_EVENT = r'[\w·-]{2,48}?'
_WHEN = re.compile(rf'({_EVENT})(?:的?(?:时间|日期))?(?:是|在)?(?:何时|什么时候|哪天|何日|几号)(\w{{0,8}})')
_OWNER = re.compile(rf'({_EVENT})(?:由?谁负责|的?负责人(?:是?谁|呢))|谁负责({_EVENT})')
_ASSIGNMENT = re.compile(
    rf'({_EVENT})(?:(?:改|恢复)?由[\w·-]{{2,16}}(?:负责|主管|牵头)|的?负责人[是为:][\w·-]{{2,16}})|'
    rf'[\w·-]{{2,16}}负责(?:[在于](?:当天|次日|{_DATE.pattern}))?({_EVENT})'
)
_SCHEDULE = re.compile(
    rf'({_EVENT})(?:的?(?:时间|日期))?(?:定[于在]|安排在|将[在于]|在|于|是|为|:)?'
    rf'(?:[上下本这]个?)?(?:\d{{4}}年(?=\d{{1,2}}月))?(?:{_DATE.pattern})'
    rf'(?:[上中下]午|晚上|早上)?(\w{{0,8}})'
)
_QUALIFIED = re.compile(r'[?若拟未否或不]|如果|可能|预计|原定|取消|撤销|改为|待定|待确认|计划|暂定')


def _request(part):
    part = _clean(part).rstrip('?.。').removeprefix('请问')
    part = re.sub(r'^(?:现在|目前|当前)(?=谁负责)', '', part)
    if re.search(r'[和与及或]|分别|何地|最终|实际|原定|最初|最早|当时', part):
        return None
    if m := _WHEN.fullmatch(part):
        return 'calendar', m[1], m[2].removesuffix('的')
    if m := _OWNER.fullmatch(part):
        return 'owner', (m[1] or m[2]).removesuffix('目前'), ''
    return None


def request_subject(part):
    """Name in a simple explicit question, or None for a context-dependent one."""
    request = _request(part)
    return request[1] if request else None


def _clause_binding(request, clause):
    kind, subject, action = request
    clause = re.sub(r'^(?:随后|后来|最终)?(?:已经?|现已)?确认(?=.{2})', '', clause)
    if _QUALIFIED.search(clause) or _UNSETTLED.search(clause):
        return None
    if kind == 'owner':
        if m := _ASSIGNMENT.fullmatch(clause):
            return (m[1] or m[2]) == subject
    elif m := _SCHEDULE.fullmatch(clause):
        if action and m[1] == subject + action and not m[2]:
            return True
        if m[1] != subject:
            return False
        # Extra location or timing information is not an incompatible
        # milestone. Leave unparsed complements to the semantic review.
        if m[2] and action:
            if action == m[2]:
                return True
            actions = {action, m[2]}
            if actions & {'启动', '开始', '举行', '进行'} and actions & {'完成', '结束', '终止', '停用'}:
                return False
        elif (m[2] or action) in ('', '举行', '启动', '开始', '进行'):
            return True
    return None


_VOID = re.compile(r'取消|撤[销回]|作废|不了|未获批准|尚未生效|暂定|原定|'
                   r'\b(?:cancelled|canceled|revoked|withdrawn|provisional)\b', re.I)


def _unresolved(sentence):
    return qualifications.conditional(sentence) or _VOID.search(sentence)


_DIRECT_OWNER = re.compile(
    rf'(?P<correction>更正:)?(?P<subject>{_EVENT})'
    r'(?:(?P<verb>改由|恢复由|由)(?P<actor>[\w·-]{2,16})负责|'
    r'的?负责人(?P<link>改为|是|为|:)(?P<name>[\w·-]{2,16}))'
)


def owner_statement(question, body, title=''):
    """Read only one complete, affirmative assignment for the requested role.

    This can invalidate stale evidence. It cannot create a new fact or
    authorize a citation. Scope, project and chronology belong to the caller.
    """
    request = _request(question)
    if not request or request[0] != 'owner':
        return None
    text = _clean(body).rstrip('。.').strip()
    if (qualifications.disclaimed(title) or _unresolved(title) or _UNSETTLED.search(title)
            or '?' in text):
        return None
    clause, _, rest = text.partition(',')
    if rest and (_QUALIFIED.search(rest) or _UNSETTLED.match(rest.lstrip()) or '负责' in rest):
        return None
    match = _DIRECT_OWNER.fullmatch(clause)
    if not match or match['subject'] != request[1] or _unresolved(text):
        return None
    actor = match['actor'] or match['name']
    if _UNSETTLED.search(actor) or _QUALIFIED.search(actor):
        return None
    return actor, bool(match['correction'] or match['verb'] in ('改由','恢复由') or match['link']=='改为')


def uncertain_answer(part, quote):
    """A condition can answer a hypothetical, but not fill an actual date or owner."""
    if qualifications.conditional(part) or _VOID.search(part):
        return False
    request = _request(part)
    if not request and not (intent(part) in ('calendar','deadline') or
                            re.search(r'谁.{0,8}负责|负责人.{0,3}谁|\bwho\b',part,re.I)):
        return False
    sentences = qualifications.sentences(_clean(quote))
    if not any(_unresolved(t) for t in sentences):
        return False
    # A separate affirmative sentence can establish the requested relation.
    for sentence in sentences:
        if _unresolved(sentence):
            continue
        if request and any(_clause_binding(request, clause.strip()) is True
                           for clause in re.split('[,，]',sentence)):
            return False
        if not request and intent(part) in ('calendar','deadline') and _DATE.search(sentence):
            return False
        if request and request[1] in sentence and request[0]=='calendar' and _DATE.search(sentence):
            return False
    return True


def binding(part, quote):
    """True for an explicit local binding, False for a mismatch, else None.

    Compare each subject with the relation in its own clause. A date belonging
    to an adjacent subject must not be lent to the requested event.
    """
    request = _request(part)
    if request:
        results = {_clause_binding(request, clause.strip())
                   for sentence in qualifications.sentences(_clean(quote))
                   if not _unresolved(sentence)
                   for clause in sentence.split(',') if clause.strip()}
        if True in results:
            return True
        if False in results:
            return False
        if '?' in quote or '？' in quote:
            return False
    return None


def date_completion(part, quote):
    """An already visible date may fill a gap only for a single direct event."""
    request = _request(part)
    clause = _clean(quote).removesuffix('。').removesuffix('.')
    return bool(request and request[0] == 'calendar' and
                _clause_binding(request, clause) is True)

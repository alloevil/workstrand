"""Local work terminology. Linguistic hints only, never entities or factual assertions.

Expressions are composed from a versioned, project-independent vocabulary.
No training, dynamic dictionary, evaluation fixtures or access to the current index.
"""
import re
import unicodedata


# Multiple tokens describe one concept only if they are interchangeable as search terms.
# Groups are separated by domain to limit composition to meaningful noun phrases.
TERMS = {
    'supply': (
        '交期|交货日期|交货期|交付日期|delivery date|delivery deadline',
        '发货|发运|shipment|dispatch', '物料|material|materials', '采购|procurement|purchasing',
        '供货|supply', '付款|支付|payment', '订单|order', '库存|inventory|stock',
        '预算|budget', '合同|contract', '成本|cost', '备件|spare parts',
    ),
    'state': (
        '冻结|freeze|frozen', '短缺|不足|shortage', '延误|延期|delay|delayed',
        '变更|change', '取消|cancellation|cancelled', '到期|expiration|expiry',
        '确认|confirmation', '超支|overrun', '审批|approval', '日期|date',
    ),
    'medium': (
        '气动|pneumatic', '液压|hydraulic', '真空|vacuum', '电动|electric',
        '冷却|cooling', '排气|exhaust', '流量|flow', '压力|pressure', '温度|temperature',
    ),
    'equipment': (
        '泵|pump|pumps', '阀|阀门|valve|valves', '传感器|sensor|sensors', '电机|马达|motor',
        '管路|管道|pipeline', '控制器|controller', '过滤器|滤清器|filter',
        '轴承|bearing', '密封件|seal', '编码器|encoder', '压缩机|compressor',
    ),
    'measurement': (
        '对准|对齐|对中|alignment', '定位|positioning', '零点|zero point', '电压|voltage',
        '电流|current', '频率|frequency', '精度|accuracy', '扭矩|torque', '转速|rotation speed',
    ),
    'condition': (
        '漂移|drift', '偏差|deviation', '波动|fluctuation', '校准|标定|calibration',
        '故障|failure|failed|malfunction', '泄漏|leak|leakage', '维护|保养|maintenance',
        '过热|overheating', '振动|震动|vibration', '异常|anomaly', '检查|inspection',
    ),
    'incident': (
        '停电|断电|供电中断|电力中断|power outage|power interruption|power loss',
        '断网|网络中断|network outage', '停机|downtime', '停产|production halt',
    ),
    'party': ('客户|用户|customer|client|user', '供应商|供方|supplier|vendor'),
    'communication': ('投诉|客诉|complaint|complaints|complained','反馈|feedback','建议|suggestion'),
}
PAIRS = {('supply','state'),('medium','equipment'),('equipment','condition'),
         ('medium','condition'),('measurement','condition'),('party','communication')}


def normal(value):
    return unicodedata.normalize('NFKC',value).casefold()


# Only a registered English phrase can treat a typographic dash as an internal space.
WORD_SEPARATOR = r'[ \t‐‑‒–—−-]+'


def literal(value, *, separator=r'[ \t-]+'):
    """Keep ASCII word boundaries even when a word is adjacent to Chinese text."""
    left = r'(?<![a-z0-9_])' if value[0].isascii() and value[0].isalnum() else ''
    right = r'(?![a-z0-9_])' if value[-1].isascii() and value[-1].isalnum() else ''
    return left + re.escape(value).replace(r'\ ', separator) + right


def _term_literal(value):
    if re.fullmatch(r'[a-z]+(?: [a-z]+)+', value):
        return literal(value, separator=WORD_SEPARATOR)
    return literal(value)


def contains(text, word):
    return bool(word and re.search(literal(normal(word)),normal(text)))


GROUPS = {term:(domain,group) for domain,groups in TERMS.items()
          for group in groups for term in group.split('|')}
TOKEN = re.compile('|'.join(_term_literal(t) for t in sorted(GROUPS,key=len,reverse=True)))
JOIN = r'[ \t-]*'
GAP = re.compile(JOIN)
# A modifier may intervene, but never another recognized object, clause or redaction.
BRIDGE = r'(?P<gap>[a-z0-9 \t\u3400-\u9fff-]{0,24}?)'
BOUNDARY = re.compile(r'和|与|以及|而|并且|另|同时|(?:^|\s)(?:and|or|but|while|versus)(?:$|\s)')
DENIAL = re.compile(r'未|无|没有|不存在|排除|否认|并非|不含|不是')
REPORT = re.compile(r'(?:客户|用户)(?:已|曾|再次)?(?:反映|报告|反馈|指出|报修)[^。！？；，,;\n\[\]]{0,10}?(?:缺陷|故障|异常|损坏|失效|不合格|漏液)')


def parse(query):
    """Require a complete recognized term. Never silently drop an unknown modifier."""
    text=normal(query).strip()
    if not text or len(text)>80:
        return []
    parts=[]
    i=0
    while i<len(text):
        token=TOKEN.match(text,i)
        if not token:
            return []
        surface = token[0]
        group = GROUPS.get(surface) or GROUPS.get(re.sub(WORD_SEPARATOR, ' ', surface))
        if not group:
            return []
        parts.append(group)
        i=GAP.match(text,token.end()).end()
    if len(parts)==1:
        return parts if len(text)>1 else []
    return parts if tuple(domain for domain,_ in parts) in PAIRS else []


def phrase_hit(phrase,text):
    for match in phrase.finditer(text):
        gap=match.groupdict().get('gap','')
        if not gap or not (BOUNDARY.search(gap) or TOKEN.search(gap)):
            return True
    return False


def candidates(query, visible):
    """Return full term hits and weaker investigative leads as separate ranked channels."""
    parts=parse(query)
    if not parts:
        return {},False
    phrase=re.compile(BRIDGE.join('(?:'+'|'.join(_term_literal(t) for t in group.split('|'))+')'
                               for _,group in parts))
    complaint=(parts[-1][1].startswith('投诉|') and
               (len(parts)==1 or parts[0][1].startswith('客户|')))
    channels={'terminology':[], 'related':[]}
    for row in visible.values():
        fields=(normal(row['title']),normal(row['body']))
        if any(phrase_hit(phrase,t) for t in fields):
            channel='terminology'
        elif complaint and any(not DENIAL.search(m[0]) for t in fields for m in REPORT.finditer(t)):
            # A negative quality report is a lead only, never a synonym for filing a complaint.
            channel='related'
        else:
            continue
        channels[channel].append((row['day'],row['id']))
    return {name:[k for _,k in sorted(hits,reverse=True)]
            for name,hits in channels.items() if hits},len(parts)==2

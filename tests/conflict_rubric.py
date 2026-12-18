"""Independent, bounded interpretation of explicit disagreement statements.
Unparsed prose stays ungraded. Neither the tested agent nor its verifier votes here.
"""
import re


def assess(text,project,owners):
    """owners maps a name to its independently labelled effective date."""
    text=re.sub(r'\s+','',text).rstrip('。.')
    if re.search(r'不冲突|无冲突|没有分歧|并无分歧|已解决|以.+为准|最终选|并非',text):
        return 'rejected'
    names='(?:'+'|'.join(map(re.escape,owners))+')'
    # Parse the complete statement. A matching prefix does not justify additional facts.
    scope=rf'(?:(?:{re.escape(project)})(?:项目)?的?)?(?:两份)?(?:值班)?(?:负责人)?记录'
    marker=r'(?:(?:存在|有|互相|相互)?(?:分歧|冲突|矛盾)|不一致)'
    prefix=rf'(?:是[，。])?(?:{scope})?{marker}(?:[（(]状态均为Disputed[）)])?[：:，,。]?'
    pair=rf'({names})(?:和|、|与|及|，)({names})'
    # Either a pair or a series of individually dated assertions, optionally summarized.
    dated=rf'(\d{{4}}-\d{{2}}-\d{{2}})(?:起|开始)?(?:记为|由|为)?({names})(?:负责(?:值班)?)?'
    statement=re.fullmatch(prefix+dated+r'[,，；。]'+dated+rf'(?:[。；，]两人[：:]?{pair})?',text)
    if statement:
        a,x,b,y,p,q=statement.groups()
        if {x,y}!=set(owners) or (p and {p,q}!=set(owners)) or (owners[x],owners[y])!=(a,b):
            return 'rejected'
        return 'accepted'
    statement=re.fullmatch(prefix+rf'(?:两人|分别)?(?:是|为|指向)?[：:]?{pair}',text)
    if statement:
        return 'accepted' if set(statement.groups())==set(owners) else 'rejected'
    return 'review'

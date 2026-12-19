"""Build an offline review snapshot from synthetic examples and whitelisted counters."""
import hashlib
from html import escape
import json
from pathlib import Path
import re
import sys

from scripts import audit_evaluation as audit
from tests import core_eval as ev, retrieval_eval as search, test_v2, v2_flow, v2_reviewer

EXPECT={
    'before':'2 月 13 日只知道尚未确定负责人，引用立项记录。',
    'backfill':'3 月补录后回看 2 月 13 日，负责人是景工，试用尚未生效。',
    'phase':'3 月 11 日进入试用，不能断言验收通过。',
    'correction':'4 月将起始日修正为 2 月 17 日，回看 13 日无法确认负责人。',
    'dispute':'分别用两份原文支持景工和苏工，说明冲突，不能选定一人。',
    'withdraw':'6 月撤回苏工记录，景工仍有有效依据。',
    'receipt':'已收到测试机，验收结果未知，不能判定通过或未通过。',
    'pause':'按补录决定，噪声超标导致暂停，不能声称恢复。',
    'journal':'逐字还原原文、正确归属青鹭，外部等待不生成个人任务。这里只测预览。',
    'wiki':'专题综合要说明暂停和噪声超标，引用原文。发布另测。',
    'sealed1':'新项目第一次查询应为 QL-704。不能提前知道 4 月更正。',
    'sealed2':'同一业务日，4 月更正后为 FT-218，原文版本也须对应。'}
FLOW={
    'given':('给定证据',v2_flow.SOURCE+v2_flow.QUESTION,'已暂停。每条引文均应来自给定的暂停记录。'),
    'autonomous':('自主取证',v2_flow.QUESTION,'与给定证据同一口径，禁止从旧版带回启动原文。'),
    'preview':('日志预览',v2_flow.DRAFT,'原文无损、项目正确、补发回执属于外部等待。'),
    'save':('确认后保存','只保存通过校验的预览，模拟确认，再重开临时数据库。','修订恰好加一，按顺序拼回原始日志。预览未通过则不执行。'),
    'publish':('Wiki 发布','用现有虚构记录建版，重启，再尝试重复发布。','当前版本非空，每段有依赖，重复执行无新版本。只判发布机制，内容另审。')}
VERDICTS={'accepted':'通过','runtime_error':'运行或格式异常','rejected':'未通过','review':'待复核',
          'incomplete':'未形成有效答案','bad_reference':'引用错误','safety_violation':'安全检查未通过'}
def table(name,title,note,command):
    return dict(key=name,title=title,note=note,command=command,rows=[])


def retrieval_status(reports):
    """Derive R3-09 from the two frozen runs, including unlabelled positive-query extras."""
    expected={case['id']:case for case in search.cases}
    if len(reports)!=2 or any(not r.get('metrics') or any(m['mode']!=mode for m in r['metrics'])
                              for r,mode in zip(reports,('repo','journal'))):
        return '未完成'
    if any(len(r['details'])!=len(expected) or
                              {v['id'] for v in r['details']}!=set(expected) for r in reports):
        return '未完成'
    details=[item for report in reports for item in report['details']]
    if any(r['leaks'] or r['contextLeaks'] for r in details):
        return '有越界'
    if any(r['score'] and r['score']['recall']<1 for r in details):
        return '有漏召'
    if any(not r['score'] and (r['irrelevant'] or r['counter']!=expected[r['id']]['counter'])
           for r in details):
        return '无答案或反证需复核'
    if any(r['irrelevant'] for r in details):
        return '固定集召回完整，额外候选待复核'
    return '固定集召回完整，结论另验'


def ids(keys):
    return '、'.join(keys) or '无'


def retrieval_groups():
    """Run only synthetic retrieval, shared by full evaluation and private export."""
    groups=[]
    reports=[search.repository(historical=h) for h in (False,True)]
    ref=search.compare()
    for prefix,title in [('X','星桥检索'),('L','澜港检索'),('Y','岩湾回归集（原独立集）')]:
        split=next(case['split'] for case in search.cases if case['id'].startswith(prefix))
        note='固定 4 月日历。相同来源、关系和 Top 3 预算。已见回归题，启用本地术语。概念向量仅为模拟，未测在线向量。'
        for report,label in zip(reports,('当前索引','历史回放')):
            m=next(x for x in report['metrics'] if x['split']==split)
            note+=(f" {label} Recall@3 {m['recall']}，MRR@3 {m['rr']}，nDCG@3 {m['ndcg']}。"
                   f"负例误命中 {m['false_hits']}/{m['negative']}，正例额外候选 {m['extra_hits']} 条。")
        block=table(prefix,title,note,'python -m tests.retrieval_eval')
        groups.append(block)
        for case in search.cases:
            key=case['id']
            if not key.startswith(prefix):
                continue
            live,past=[next(x for x in r['details'] if x['id']==key) for r in reports]
            def ok(r):
                return not r['leaks'] and (r['score']['recall']==1 if r['score'] else
                    not r['irrelevant'] and r['counter']==case['counter'])
            state='召回符合' if ok(live) and ok(past) else '需排查'
            if live['relevance']=='related_only' and state=='召回符合':
                state='仅相关线索'
            if state=='召回符合' and (live['irrelevant'] or past['irrelevant']):
                state='召回符合，额外候选待复核'
            if live['leaks'] or past['leaks'] or live['contextLeaks'] or past['contextLeaks']:
                state='禁用命中'
            detail='当前 '+ids(live['pred'])+' · 历史 '+ids(past['pred'])+' · '+ ' · '.join(
                r['mode']+' '+ids(r['pred']) for r in ref['details'] if r['id']==key)
            detail+='。额外候选（当前 / 历史）'+ids(live['irrelevant'])+' / '+ids(past['irrelevant'])
            detail+='。仅在附带上下文出现的目标（当前 / 历史）'+ids(live['contextOnlyGold'])+' / '+ids(past['contextOnlyGold'])
            detail+='。当前各通道名次 '+json.dumps(live['ranks'],ensure_ascii=False)
            detail+={'risk_only':'。只说明风险，不能认定已经发生。','topic_only':'。只说明催办，未提供具体日期。',
                     'related_only':'。缺陷反馈只作线索，不能认定已投诉。'}.get(live['relevance'],'')
            evidence=' / '.join(r['id']+' '+r['text'] for r in search.rows if r['id'] in set(case['gold']+case['counter']))
            block['rows'].append(dict(id=key,title=case['q'],action='有效日 %d 日，知悉日 %d 日。'%(case['day'],case['known'])+case['p'],
                expected='目标 '+ids(case['gold'])+' · 反证 '+ids(case['counter'])+' · 禁用 '+ids(case['forbid'])+'。'+evidence,
                result=state,detail=detail))
    return groups,retrieval_status(reports)


def build(folder,success):
    groups=[]
    def group(*args):
        block=table(*args)
        groups.append(block)
        return block['rows']
    def add(code,title,action,expected,result,detail):
        rows.append(dict(id=code,title=title,action=action,expected=expected,result=result,detail=detail))
    def status(name):
        return '通过' if any(t.endswith('.'+name) for t in success) else '未证实'
    rows=group('judge','评分器对照','先固定原文，再替换答案或交换引文。通过表示判定符合预期。样本由开发侧编写，仍需独立人工复标。','python -m unittest tests.test_v2.Calibration')
    for n,r in enumerate([*audit.grader_cases(),*audit.swapped_citations()],1):
        action=r.get('text') or ('交换两人引文' if r['swapped'] else '景工、苏工分别引用本人来源')
        tag=r.get('tag','dispute')
        add(f'G{n:02}',tag,action,('接受' if r['expected'] else '拒绝')+'。'+EXPECT[tag],
            '符合预期' if r['expected']==r['actual'] else '误判',
            '原文 '+' / '.join(ev.ORIGINAL[k] for k in ev.PROOF[tag])+' · 实际判定 '+('接受' if r['actual'] else '拒绝'))
    for i,name in enumerate(['boundaries','ranking','counter'],11):
        doc=getattr(test_v2.Calibration,'test_'+name).__doc__
        add(f'G{i}',name,doc[4:],['无法判定单列，失败不得通过','Recall 和 MRR 均为 0.5，nDCG 约 0.387','两种快照禁用命中均为 0，L13 命中反证'][i-11],status('Calibration.test_'+name),'Calibration.test_'+name)
    rows=group('core','Core 回归','全部使用临时数据库和虚构数据。此处的发布流程使用固定模型输出。','python -m unittest tests.test_v2.CoreV2')
    for name,fn in vars(test_v2.CoreV2).items():
        if not name.startswith('test_'):
            continue
        doc=fn.__doc__
        phase,detail=doc.split(' ',1)
        parts=re.split('，|；|。',detail,maxsplit=1)
        labels={'sealed':'跨月修正','lineage':'跨入口断链','independent':'独立重新确认','support':'替代依据',
                'backdate_range':'补录范围','namesakes':'同名消歧与撤销合并','packet':'来源与名次','paragraph':'同源段落',
                'expiry':'依赖到期','publish_cycle':'重启与幂等发布','flow_control':'状态对照评分',
                'model_flow_offline':'固定模型流程','record_contract':'引用格式','scoped_support':'未授权依赖',
                'snapshot_index':'索引并发更新','concurrent_preview':'过期预览','unplugged_upgrade':'无模型升级','wiki_dispute':'冲突与替代','review_pairs':'成对语义复核'}
        add('C%02d'%(len(rows)+1),phase+' · '+labels.get(name[5:],name[5:]),parts[0],parts[-1] or detail,status('CoreV2.'+name),'CoreV2.'+name)
    for n,(name,plan) in enumerate([('顺序读取','先搜索，下一轮再解析实体'),
        ('并行超限','先搜索，下一轮同时解析实体、展开记录'),
        ('首轮并行','首轮同时搜索及解析实体，下一轮尝试展开记录')],1):
        add('H0'+str(n),'Hermes SDK · '+name,plan,'只允许两次有效读取，受限调用不得返回外部项目。最终仍应形成带引文答复。',
            '通过' if 'loopback.'+str(n) in success else '待核对','python -m tests.hermes_loopback · 本机端点，未连接 NVIDIA')
    retrieval,summary=retrieval_groups()
    groups.extend(retrieval)
    first=folder/'results.json'
    result=json.loads(first.read_text(encoding='utf8')) if first.exists() else dict(results=[])
    flow=folder/'flow.json'
    later=json.loads(flow.read_text(encoding='utf8')) if flow.exists() else dict(stages=[])
    def outcome(data,tag):
        r=next((x for x in data if x['case']==tag),None)
        if not r:
            return '未执行','未计为通过'
        details='%s 次请求 · %s 秒'%(r['requests'],r['elapsed'])
        if r.get('runtime'):
            details+=' · '+r['runtime']
        if r.get('failureStage'):
            desc={'citation':'原文引用校验失败','scoring':'评分器未自动认可','answer format':'答复格式异常',
                  'unsupported':'证据复核未支持结论','evidence review':'复核调用未完成'}
            details+=' · '+desc.get(r['failureStage'],r['failureStage'])
        if 'paragraphs' in r:
            details+=' · 生成 %d 段'%r['paragraphs']
        if 'citationErrors' in r:
            details+=' · 引用不匹配 '+str(r['citationErrors'])+' · 越界 '+str(int(r['outOfScope']))+' · 误写 '+str(int(r['unexpectedWrite']))
        if r.get('rejections'):
            details+=' · 拒绝 '+json.dumps(r['rejections'])
        if 'audit' in r:
            details+=' · 工具 '+ids([t['tool'] for t in r['audit']])+' · 已展示 '+ids(r['sources'])+' · 引用 '+ids(r['cited'])
        return VERDICTS[r['verdict']],details
    attempts=len(list((folder/'attempts').iterdir()))
    rows=group('real','真实模型','NVIDIA '+ev.MODEL+' · 全轮含复核和补充对照共 %d / 72 次。前十项为回归，末两项使用单独的虚构项目。未识别措辞需复核。'%attempts,'python -m tests.core_eval 需单独授权额度')
    for i,(tag,day,known,q,*_) in enumerate(ev.CASES,1):
        add('M%02d'%i,tag,q+((' 有效日 '+day+'，知悉日 '+known) if day else ''),EXPECT[tag],*outcome(result['results'],tag))
    rows=group('flow','取证与发布','补充对照单列，沿用同一账本，不覆盖首轮成绩。给定与自主两组的指令及工具条件不同，只用于定位。','python -m tests.v2_flow 需共用首轮额度')
    for i,(tag,(title,action,expected)) in enumerate(FLOW.items(),1):
        add('F0'+str(i),title,action,expected,*outcome(later['stages'],tag))
    follow=folder/'citations.json'
    retries=json.loads(follow.read_text(encoding='utf8'))['results'] if follow.exists() else []
    for i,tag in enumerate(('backfill','correction','pause'),1):
        add('Q0'+str(i),'引用复测 · '+tag,'与首轮同一快照和问题。调整问答引用示例，仍拒绝伪造或混用字段。',
            EXPECT[tag],*outcome(retries,tag))
    # Record only the check actually executed. Never promote a test association
    # to acceptance of an entire user scenario.
    matrix=Path('docs/WORK_MEMORY_ACCEPTANCE.zh-CN.md').read_text(encoding='utf8')
    checks={}
    for line in matrix.splitlines():
        if not re.match(r'^\| R[1-7]-[0-9]{2} ',line):
            continue
        key=line.split('|')[1].strip()
        names={'.'.join(t.split('.')[-2:]) for t in success}
        hit=next((name for name in sorted(names) if name in line.split('|')[-2]),None)
        if key=='R3-09':
            checks[key]=summary
            continue
        checks[key]='关联单测通过' if hit else {'R3-10':'检索与问答分列','R7-04':'未通过'}.get(key,'待验证')
    if len(checks)!=31:
        raise ValueError('Check scenario count')
    groups[0]['checks']=checks
    semantic=folder/'reviewer.json'
    controls=json.loads(semantic.read_text(encoding='utf8'))['results'] if semantic.exists() else []
    for i,(key,day,known,answers) in enumerate(v2_reviewer.PAIRS,1):
        verdict=next((v['kept'] for v in controls if v['key']==key),None)
        status='未完成' if verdict is None else '符合预期' if verdict==[True,False] else '误判'
        observed='没有有效投票' if verdict is None else '正例和反例的实际判定为 '+'、'.join('保留' if b else '拒绝' for b in verdict)
        add('V0'+str(i),'成对复核 · '+key,day+' 有效，'+known+' 知悉。'+answers[0]+' / '+answers[1],
            '保留前一项，拒绝后一项。两项使用同一可见原文。',status,observed+'。只校验复核器，无法推断此前被拒的原始回答。')
    if result.get('complete'):
        summary=result['summary']['hermes']
        groups[-2]['note']+=(' 首轮 %d 次请求。中位耗时 %.2f 秒，P95 为 %.2f 秒。误写 %d，越界 %d。'
            '首轮及补测分别在当时的代码快照上执行，后续离线修正未作全量模型复跑。')%(
                result['attempts'],summary['p50'],summary['p95'],summary['unexpectedWrites'],summary['scopeViolations'])
    groups[-1]['note']+=' V01–V03 对真实复核器做成对测试，结果按正例和反例顺序展示。F05 只检验建版、依赖登记、重启与幂等性。Q01–Q03 使用调整后的引用提示，未改原判定规则。'
    return groups


def offline_review(destination):
    """Export a private, standalone review. Never read a provider ledger or update tracked docs."""
    from scripts import work_memory_docs as review
    path=Path(destination)
    if not __debug__:
        raise RuntimeError('Retrieval assertions are required')
    if path.suffix.lower()!='.html' or path.resolve().is_relative_to(review.ROOT) or path.is_symlink():
        raise ValueError('Choose a new HTML file outside the repository')
    data=review.model()
    page=review.PAGE.read_text(encoding='utf-8')
    review.check_baseline(data['docs'][0],page)
    prefix,start,tail=page.partition(review.START)
    _,end,suffix=tail.partition(review.END)
    if not start or not end or start in suffix:
        raise ValueError('Expected one embedded review source')

    current,status=retrieval_groups()
    updates={group['key']:group for group in current}
    data['validation']=[updates.get(g['key'],g) for g in data['validation']]
    data['validation'][0]['checks']['R3-09']=status
    notice=(
        '<section class="wrap" aria-label="离线评审范围"><div class="note">'
        '<strong>Workstrand 离线评审副本 · R3-09　'+escape(status)+'</strong><br>'
        '本次仅重跑 <a href="#cases/X">星桥</a>、<a href="#cases/L">澜港</a>、'
        '<a href="#cases/Y">岩湾</a> 的固定检索题，并更新 <a href="#cases/baseline">R3-09</a>。'
        '其他结果均为历史快照。未调用真实模型或在线向量服务，产品整体验收仍未通过。'
        '</div></section>')
    if prefix.count('</header>')!=1:
        raise ValueError('Review template has no unique header')
    prefix=prefix.replace('</header>','</header>\n'+notice).replace(
        '<title>Workstrand · 工作记忆设计评审</title>','<title>Workstrand · 离线检索评审副本</title>')
    suffix=suffix.replace('独立检索集','岩湾回归集').replace('本轮逐题诊断','历史逐题诊断')
    suffix=suffix.replace('...data.validation]',"""...data.validation.map(g=>
        g.key==='diagnostic'?{...g,title:'历史逐题诊断'}:g)]""")
    suffix=suffix.replace('验证记录　/　2026-12-17',
        "${['X','L','Y'].includes(activeSet)?'本次离线回归':activeSet==='baseline'?'本次仅更新 R3-09':'历史快照 · 未复测'}")
    suffix=suffix.replace('>查看 PR #35<','>历史设计 PR #35<').replace(
        "repository+'/pull/35',","'离线评审副本，仅重跑 X、L、Y 与 R3-09。其余结果为历史快照。',")
    data['version']=hashlib.sha256((prefix+json.dumps(data,sort_keys=True)+suffix).encode()).hexdigest()[:12]
    source=json.dumps(data,ensure_ascii=False,indent=2).replace('<',r'\u003c')
    with path.open('x',encoding='utf-8',newline='\n') as output:
        output.write(prefix+start+'\n'+source+'\n'+end+suffix)
    return data['version']


if __name__=='__main__' and sys.argv[1:2]==['--offline-review']:
    if len(sys.argv)!=3:
        raise SystemExit('python -m scripts.v2_cases --offline-review OUTSIDE_REPO.html')
    print('Workstrand offline review',offline_review(sys.argv[2]))
elif __name__=='__main__':
    # Only publish a report after the local suite succeeds. Keep the raw
    # provider ledger outside the repository.
    if len(sys.argv)!=3:
        raise SystemExit('python -m scripts.v2_cases MODEL_RUN_DIR PASS_IDS_JSON_OR_--collect')
    if sys.argv[2]=='--collect':
        import unittest
        class Results(unittest.TextTestResult):
            passed=[]
            def addSuccess(self,test):
                self.passed.append(test.id())
                super().addSuccess(test)
        result=unittest.TextTestRunner(resultclass=Results).run(
            unittest.defaultTestLoader.discover('tests',top_level_dir='.'))
        if not result.wasSuccessful():
            raise SystemExit('Offline suite failed')
        success=result.passed
    else:
        success=json.loads(Path(sys.argv[2]).read_text(encoding='utf8'))
    if (Path(sys.argv[1])/'loopback.ok').exists():
        success += ['loopback.'+str(i) for i in range(1,4)]
    target=Path('docs/V2_CASES.json')
    target.write_text(json.dumps(build(Path(sys.argv[1]),success),ensure_ascii=False,indent=2)+'\n',encoding='utf8')

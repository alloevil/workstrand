"""Refresh the offline review from the Markdown sources, or check it for drift."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / 'docs/Workstrand-Review.html'
# The user requirement ID is the join key for both documents and runnable checks.
TRACE = {
    'R1': ('entry.suggest work_memory.propose entry.validate work_memory.fact_votes work_memory.review_preview',
           'work_preview daily_roles_survive_save_and_review ownership_and_decision_review review_unavailable_preserves_raw'),
    'R2': ('entry.draft_history entry.recall entry.reviewed_facts work_memory.propose',
           'work_preview journal_to_answer recall_corrected_meaning history_decision_precedence history_limits_across_tools'),
    'R3': ('intelligence.agent intelligence.run_reader runtime_agent.run_hermes work_memory.excerpt intelligence.verify claims.render',
           'read_only_tools journal_to_answer open_expands_without_promoting_unseen_text reader_shares_evidence_and_fallback delivery_hint_preserves_proof full_source_boundary free_text_cut_off_correction'),
    'R4': ('work_memory.dated_rows work_memory.historical_projects memory_engine.snapshot memory_engine.projected',
           'past_project_picker two_clocks scope_intersection_and_fail_closed_inputs two_clocks_manual_checks historical_source_is_read_only'),
    'R5': ('intelligence.queue intelligence.wiki_once work_memory.wiki_sources',
           'wiki_resolves_to_originals worker_refreshes_wiki_after_extraction wiki_copy_never_proves_itself wiki_sources_bounded_with_mixed_pages'),
    'R6': ('intelligence.sag_allowed intelligence.external_context server.sag', 'external_consent once_only_sag agent_transport'),
    'R7': ('memory_engine.snapshot server.setup work_memory.validate_request', 'two_clocks agent_transport historical_source_is_read_only review_unavailable_preserves_raw'),
}
START = '<script type="application/json" id="source">'
END = '</script>'


def read(path):
    return (ROOT / path).read_text(encoding='utf-8')


def symbols(path, cls=None):
    tree = ast.parse(read(path))
    if cls:
        tree = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == cls)
    return {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}


def check_baseline(product, page):
    # Reviewed version 9c063d75342b. Implementation notes and test links can evolve
    # independently. Change these two hashes only when the product baseline changes.
    examples = page.partition('const examples=')[2].partition('const stages=')[0]
    if hashlib.sha256(product.encode()).hexdigest() != '10b95bc24ab8d462c92ba4f64bf60b6255d39d322b2d39966609ed72e7056499':
        raise ValueError('Product requirements differ from review 9c063d75342b')
    if hashlib.sha256(examples.encode()).hexdigest() != '52309981519beaa26cc4e0e0f731d00c179744d31c01e1f96aabb49cc4a9ba1d':
        raise ValueError('Scenarios differ from review 9c063d75342b')


def core_model(design):
    """Use the technical review as the source for the interactive Core view."""
    def section(title, level=2):
        prefix = '#' * level + ' '
        _, marker, rest = design.partition('\n' + prefix + title + '\n')
        if not marker:
            raise ValueError('Missing design section ' + title)
        return re.split(r'^#{1,' + str(level) + '} ', rest, maxsplit=1, flags=re.M)[0].strip()

    def table(text, keys, width):
        rows = [[v.strip() for v in line.split('|')[1:-1]]
                for line in text.splitlines() if line.startswith('|')][2:]
        if (any(len(row) != width or not all(row) for row in rows)
                or [row[0] for row in rows] != keys):
            raise ValueError('Invalid design table ' + str(keys))
        return rows

    layers = table(section('架构决策 · Hermes Agent、标准化工具与确定性数据核心'),
                   ['Hermes Agent', '标准化工具', '确定性数据核心'], 3)
    objects = table(section('共享数据模型', 3),
                    'Source Entity Event Fact Relation Evidence Revision WikiPage'.split(), 2)
    phases = table(section('分期验收', 3), ['P' + str(i) for i in range(6)], 3)
    modules = []
    for slug, name in [('temporal', 'Temporal Memory'), ('ontology', 'Work Ontology'),
                       ('evidence', 'Evidence Engine'), ('wiki', 'Living Wiki'),
                       ('retrieval', 'Memory Retrieval')]:
        headings = re.findall(r'^### (.+?) · ' + name + '$', design, flags=re.M)
        if len(headings) != 1:
            raise ValueError('Expected one module ' + name)
        title = headings[0]
        body = section(title + ' · ' + name, 3)

        def field(label):
            values = re.findall('^' + label + ' (.+)$', body, flags=re.M)
            if len(values) != 1 or not values[0].strip():
                raise ValueError('Missing or duplicate field ' + name + ' ' + label)
            return values[0].strip()

        refs = field('关联需求').split()
        criteria = re.findall(r'^- (.+)$', body, flags=re.M)
        if not refs or set(refs).difference(TRACE) or len(set(criteria)) < 3:
            raise ValueError('Invalid trace or acceptance criteria for ' + name)
        modules.append(dict(id=slug, title=title, name=name, refs=refs, criteria=criteria,
                            current=field('已有基础'), target=field('建设目标')))
    intro = section('Workstrand Core · 演进目标').split('\n### ', 1)[0].strip()
    return dict(layers=layers, objects=objects, phases=phases, modules=modules, intro=intro)


def design_history(current, previous, items):
    """Resolve decision links from the technical document and lock the previous edition."""
    if hashlib.sha256(previous.encode()).hexdigest() != '07d00e8d45548f1d97edf85cc74384be1f8b97f5907d00793f0c381469b2e542':
        raise ValueError('Archived design changed since review 7611b782422f')
    if not current.startswith('# Workstrand 工作记忆技术设计 · V2\n'):
        raise ValueError('Missing V2 design heading')
    catalog = {c[0] for item in items for c in item['scenarios']}
    modules = {m['id'] for m in core_model(current)['modules']}
    block = current.partition('\n## 技术决策记录\n')[2].split('\n## ', 1)[0]
    decisions = []
    fields = {'阶段':'phase', '模块':'modules', '场景':'cases', '原方案':'before',
              '变更原因':'why', '目标方案':'after', '验证方法':'verify'}
    for body in block.split('\n### ')[1:]:
        heading, _, text = body.partition('\n')
        key, _, title = heading.partition(' · ')
        decision = dict(id=key, title=title)
        for label, name in fields.items():
            values = re.findall('^' + label + ' (.+)$', text, re.M)
            if len(values) != 1 or not values[0].strip():
                raise ValueError('Missing or repeated decision field ' + key + ' ' + label)
            decision[name] = values[0].strip()
        for name, allowed in [('modules', modules), ('cases', catalog)]:
            ids = decision[name].split()
            if set(ids) - allowed or len(set(ids)) != len(ids):
                raise ValueError('Invalid decision links ' + key + ' ' + name)
            decision[name] = ids
        if not title or not re.fullmatch('P[0-5]', decision['phase']):
            raise ValueError('Invalid design decision ' + key)
        decisions.append(decision)
    if ([d['id'] for d in decisions] != ['D%02d' % i for i in range(1, 9)]
            or {d['phase'] for d in decisions} != {'P' + str(i) for i in range(6)}
            or {m for d in decisions for m in d['modules']} != modules
            or {c for d in decisions for c in d['cases']} != catalog):
        raise ValueError('Incomplete design coverage')
    return dict(baseline='9c063d75342b', previous='V1', current='V2', decisions=decisions)


def model():
    docs = [read('docs/WORK_MEMORY_' + name + '.zh-CN.md') for name in ('PRD', 'DESIGN')]
    rows = re.findall(r'^\| (R\d+) \| (.*?) \| (.*?) \|$', docs[0], re.M)
    if [row[0] for row in rows] != list(TRACE):
        raise ValueError('Review the requirement IDs and update TRACE')
    sections = re.split(r'^#{2,3} ', docs[1], flags=re.M)[1:]
    tests = symbols('tests/test_desk.py', 'WorkMemory')
    matrix = read('docs/WORK_MEMORY_ACCEPTANCE.zh-CN.md')
    scenarios = re.findall(r'^\| (R\d+-\d+) \| (.*?) \| (.*?) \| (.*?) \| (.*?) \|$', matrix, re.M)
    if ({code.split('-')[0] for code, *_ in scenarios} != set(TRACE)
            or len({case[0] for case in scenarios}) != len(scenarios) or len(scenarios) < 31):
        raise ValueError('Incomplete or duplicate review scenario IDs')
    items = []
    for key, title, acceptance in rows:
        matches = [s for s in sections if re.search(r'\b' + key + r'\b', s.splitlines()[0])]
        if len(matches) != 1:
            raise ValueError('Expected one design section for ' + key)
        code, cases = TRACE[key]
        refs = []
        for symbol in code.split():
            module, function = symbol.split('.')
            path = ('backend/' if module != 'server' else '') + module + '.py'
            if function not in symbols(path):
                raise ValueError('Missing implementation ' + symbol)
            refs.append([path, function])
        checks = []
        for case in cases.split():
            if 'test_' + case not in tests:
                raise ValueError('Missing regression ' + case)
            checks.append('python -m unittest tests.test_desk.WorkMemory.test_' + case)
        if key == 'R7':
            if 'exercise' not in symbols('tests/test_service.py'):
                raise ValueError('Missing packaged service check')
            checks += ['python -m scripts.package_app', 'python -m scripts.release_check dist/Workstrand.zip',
                       'python -m tests.test_service dist/Workstrand.zip']
        if key in ('R3', 'R4', 'R7'):
            checks.append('python -m unittest tests.test_hermes_only')
        if key == 'R3':
            checks.append('python -m tests.retrieval_eval')
        cases = [case for case in scenarios if case[0].startswith(key + '-')]
        items.append(dict(id=key, title=title, acceptance=acceptance, section=matches[0].strip(), scenarios=cases,
                          code=refs, checks=checks))
    docs.append(read('docs/WORK_MEMORY_DESIGN.v1.zh-CN.md'))
    validation=json.loads(read('docs/V2_CASES.json'))
    if [g['key'] for g in validation]!=['judge','core','X','L','Y','real','flow']:
        raise ValueError('Missing V2 review group')
    diagnostic=json.loads(read('docs/DIAGNOSTIC_CASES.json'))
    if diagnostic['key']!='diagnostic' or [r['id'] for r in diagnostic['rows']]!=['Z%02d'%i for i in range(1,21)]:
        raise ValueError('Missing diagnostic cases')
    validation.append(diagnostic)
    ids=[r['id'] for g in validation for r in g['rows']]
    if set(validation[0]['checks'])!={case[0] for case in scenarios}:
        raise ValueError('Missing scenario evidence')
    for section in validation:
        if not section['rows'] or any(not all(row.get(k) for k in ('action','expected','detail','result'))
                                      for row in section['rows']):
            raise ValueError('Missing case explanation')
    if len(set(ids))!=len(ids) or any(not re.fullmatch('[A-Z][0-9]{2}',k) for k in ids):
        raise ValueError('Duplicate or invalid case ID')
    return dict(docs=docs, items=items, core=core_model(docs[1]),validation=validation,
                history=design_history(docs[1], docs[2], items))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true', help='update the embedded source block')
    args = parser.parse_args()
    current = PAGE.read_text(encoding='utf-8')
    prefix, start, tail = current.partition(START)
    _, end, suffix = tail.partition(END)
    if not start or not end or START in suffix:
        raise ValueError('Expected one embedded review source')
    data = model()
    check_baseline(data['docs'][0], current)
    # Include the hand-authored scenarios in the baseline, exclude the generated block.
    data['version'] = hashlib.sha256((prefix + json.dumps(data, sort_keys=True) + suffix).encode()).hexdigest()[:12]
    source = json.dumps(data, ensure_ascii=False, indent=2).replace('<', r'\u003c')
    updated = prefix + START + '\n' + source + '\n' + END + suffix
    if updated != current:
        if not args.write:
            raise SystemExit('Review is stale. Run python -m scripts.work_memory_docs --write and review the diff.')
        with PAGE.open('w', encoding='utf-8', newline='\n') as handle:
            handle.write(updated)
    print('Workstrand review', data['version'], len(data['items']), 'requirements')


if __name__ == '__main__':
    main()

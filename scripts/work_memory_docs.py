"""Refresh the offline review from the two Markdown sources, or check it for drift."""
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
    'R1': ('entry.suggest work_memory.propose entry.validate', 'work_preview daily_roles_survive_save_and_review'),
    'R2': ('entry.draft_history entry.recall work_memory.propose', 'work_preview journal_to_answer'),
    'R3': ('intelligence.agent work_memory.answer work_memory.run work_memory.excerpt claims.render',
           'read_only_tools journal_to_answer open_expands_without_promoting_unseen_text reader_adapters_share_evidence_and_fallback delivery_hint_preserves_proof'),
    'R4': ('work_memory.dated_rows memory_engine.snapshot memory_engine.projected', 'two_clocks scope_intersection_and_fail_closed_inputs'),
    'R5': ('intelligence.queue intelligence.wiki_once work_memory.wiki_sources',
           'wiki_resolves_to_originals worker_refreshes_wiki_after_extraction'),
    'R6': ('intelligence.sag_allowed intelligence.external_context server.sag', 'external_consent'),
    'R7': ('memory_engine.snapshot server.setup', 'two_clocks'),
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


def model():
    docs = [read('docs/WORK_MEMORY_' + name + '.zh-CN.md') for name in ('PRD', 'DESIGN')]
    rows = re.findall(r'^\| (R\d+) \| (.*?) \| (.*?) \|$', docs[0], re.M)
    if [row[0] for row in rows] != list(TRACE):
        raise ValueError('Review the requirement IDs and update TRACE')
    sections = re.split(r'^#{2,3} ', docs[1], flags=re.M)[1:]
    tests = symbols('tests/test_desk.py', 'WorkMemory')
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
        items.append(dict(id=key, title=title, acceptance=acceptance, section=matches[0].strip(),
                          code=refs, checks=checks))
    return dict(docs=docs, items=items)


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

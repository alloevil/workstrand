"""Test-only SAG subprocess. Queries can see only documents read during add."""
import json
from pathlib import Path
import sys


def main(registry, args):
    root = Path.cwd()
    op = args[0] if args[0] in ('add', 'remove', 'check') else 'query'
    assert root == Path(args[-1] if op == 'query' else args[1])
    stored = json.loads(registry.read_text(encoding='utf8')) if registry.exists() else {}
    if stored:
        assert stored['path'] == str(root)
    with registry.with_suffix('.operations').open('a', encoding='utf8') as log:
        print(json.dumps([op, str(root)]), file=log)
    result = dict(path=str(root))
    if op == 'add':
        docs = [p.read_text(encoding='utf8') for p in root.glob('*.md')]
        with registry.open('x', encoding='utf8') as f:
            json.dump(dict(result, docs=docs), f)
    elif op == 'remove':
        registry.unlink()
    elif op == 'check':
        count = len(stored.get('docs', []))
        result.update(enabled=True, coverage='included' if count else 'none',
                      roots=[dict(path=str(root))] if count else [],
                      index_ready=bool(count), indexed_files=count)
        print(json.dumps(result))
        return 0 if count else 1
    else:
        assert args[-3] == '--' and '-c' in args
        # A bilingual term map stands in for semantic search. Never return a
        # note ID or an answer, just a lookup hint derived from indexed text.
        if 'warm-up' in args[-2] and any('预热时长' in doc for doc in stored['docs']):
            print('SAG_FIXTURE 预热时长')
            return 0
        return 1
    print(json.dumps(result))
    return 0


if __name__ == '__main__':
    raise SystemExit(main(Path(sys.argv[1]), sys.argv[2:]))

"""Validate the complete browser matrix independently of the Playwright process."""
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from tests.coverage_map import validate_browser, rejected

MATRIX={(engine,seed):25 for engine in ('chromium','firefox','webkit') for seed in (8613,2359)}
MATRIX['chromium',1214]=60


def verify(reports,expected=MATRIX):
    build=dict(commit=os.environ['GITHUB_SHA'],run=os.environ['GITHUB_RUN_ID'],
               app=sha256(Path('dist/index.html').read_bytes()).hexdigest(),
               sample=sha256(Path('dist/demo/index.html').read_bytes()).hexdigest())
    seen=set()
    for report in reports:
        pair=report['engine'],report['seed']
        assert pair in expected and pair not in seen,pair
        assert report['ok'] is True and all(report[k]==v for k,v in build.items()),pair
        validate_browser(report,*pair,expected[pair])
        seen.add(pair)
    assert seen==expected.keys(),expected.keys()-seen


if __name__=='__main__':
    if not __debug__:
        sys.exit('Do not disable test assertions')
    reports=[json.loads(p.read_text(encoding='utf8')) for p in Path(sys.argv[1]).rglob('result.json')]
    verify(reports)
    first,*others=reports
    rejected(lambda:verify(others))
    rejected(lambda:verify([*reports,first]))
    for patch in (dict(ok=False),dict(commit='old'),dict(run='stale'),dict(app=''),dict(sample=''),
                  dict(errors=['pageerror']),dict(workspace=[]),dict(pages=first['pages'][:-1]),
                  dict(dialogs={**first['dialogs'],'capture':['project']})):
        rejected(lambda:verify([dict(first,**patch),*others]))
    for stub in ([],['reload','']):
        rejected(lambda:verify([dict(first,workspace=[stub]*len(first['workspace'])),*others]))
    from copy import deepcopy
    wrong=deepcopy(first)
    wrong['workspace'][0][2][0][1]='incorrect export'
    rejected(lambda:verify([wrong,*others]))
    print('Validated',len(reports),'runs, 17 dialogs plus 10 pages at two widths per run')

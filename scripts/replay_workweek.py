"""Compare the local pipeline to saved synthetic workweek traces, without invoking Hermes."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from backend import intelligence, runtime_agent
from tests import blind_quality as quality, blind_issuer, workweek


def replay(task, events, *, late=False):
    """Re-run tool reads, citations and verdict application. Never use a late reply as an actual score."""
    expected = next(e['value'] for e in events if e['event']=='result')
    calls = [e for e in events if e['event']=='tool']
    stages = [e for e in events if e['event'] in ('answer','worker_error')]
    drift = []

    def respond(server, instruction, payload, schemas, invoke):
        stage = 'review' if instruction == intelligence.REVIEW else 'answer'
        if not stages or stages[0]['stage'] != stage:
            raise AssertionError('Unexpected model call')
        entry = stages.pop(0)
        if stage=='answer':
            for call in calls:
                result = invoke.__self__.respond(call['name'],call['arguments'])
                if result != call['value']:
                    drift.append('tool')
        if entry['event']=='answer':
            return entry['text']
        if entry['error']!='TimeoutError' or stage!='review':
            raise AssertionError('Unsupported worker failure')
        if late:
            attempt = max(e['attempt'] for e in events if e['event']=='request' and e['seq']<entry['seq'])
            reply = next(e for e in events if e['event']=='response' and e['attempt']==attempt and e['seq']>entry['seq'])
            return reply['choices'][0]['content']
        raise TimeoutError('Recorded review timeout')

    cfg = dict(MODEL_URL='http://127.0.0.1:1', MODEL_NAME='offline', DRAFT_MEMORY=True)
    s = quality.s
    with TemporaryDirectory() as tmp, patch.object(s,'DATA',Path(tmp)), patch.object(s,'AUTO',False), \
            patch.object(s,'MODE','sqlite'), patch.object(s,'cfg',cfg), patch.object(s,'opt',cfg.get), \
            patch.object(quality.mem,'now',return_value=quality.instant('2026-01-01')) as clock, \
            patch.object(runtime_agent,'run_hermes',respond), \
            patch('socket.socket.connect',side_effect=AssertionError('Network forbidden')) as network:
        s.setup()
        actual = quality.execute(task,clock)
        network.assert_not_called()
    if stages:
        drift.append('unconsumed stage')
    for key in ('items','omitted','failureStage','fallback','audit','batches','runtime'):
        if actual.get(key)!=expected.get(key):
            drift.append(key)
    return actual,drift


def main(folder):
    seal = json.loads((folder/'seal.json').read_bytes())
    data = (folder/'inputs.json').read_bytes()
    if blind_issuer.digest(data)!=seal['inputs.json']:
        raise ValueError('Inputs changed')
    cases = json.loads(data)
    synthetic,_ = workweek.scenarios()
    if len(cases)!=len(synthetic):
        raise ValueError('Expected the complete workweek')
    changed = False
    for task,fixture in zip(cases,synthetic):
        for row,original in zip(task['records'],fixture['records']):
            original['id'] = row['id']
        if task!=fixture:
            raise ValueError('Expected synthetic workweek inputs')
        tag = task['tag']
        events = list(map(json.loads,(folder/'runs'/(tag+'.jsonl')).read_text(encoding='utf8').splitlines()))
        result,drift = replay(task,events)
        print(tag, 'changed: '+','.join(drift) if drift else 'reproduced', len(result['items']), 'items')
        changed |= bool(drift)
        if any(e['event']=='worker_error' and e.get('stage')=='review' and e.get('error')=='TimeoutError' for e in events):
            if any(e['event']=='response' and e['seq']>next(r['seq'] for r in events if r['event']=='result') for e in events):
                hypothetical,_ = replay(task,events,late=True)
                print(tag,'counterfactual only, late review retained',len(hypothetical['items']),'items')
    return int(changed)


if __name__=='__main__':
    sys.exit(main(Path(sys.argv[1])))

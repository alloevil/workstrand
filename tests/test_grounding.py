"""Offline controls for both journal adapters. Never connect to an endpoint."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

from backend import entry, grounding, langextract_adapter as adapter, task_judgment
from tests import extraction_eval as bench


def model(raw):
    return NS(chat=Mock(return_value=json.dumps(raw,ensure_ascii=False)),
              dump=json.dumps, task_judgment=task_judgment)


def event(text, pair='meeting.scheduled', **extra):
    event_type,stage=pair.split('.')
    return dict(text=text,event_type=event_type,stage=stage,evidence=text,**extra)


def wire(items,engine):
    if engine=='langextract':
        return dict(extractions=[dict(event=i['text'],event_attributes={k:v for k,v in i.items() if k!='text'})
                                 for i in items])
    return dict(items=items)


def classify(items, engine='light', history=(), draft=None, selected=''):
    data=dict(draft=draft or ''.join(i['text'] for i in items),projects=['Bay'],selected=selected)
    return entry.classify(model(wire(items,engine)), data, list(history),engine)['items']


def fake_extract(**kw):
    assert not kw['fetch_urls'] and kw['extraction_passes']==kw['max_workers']==1
    assert not kw['resolver_params']['enable_fuzzy_alignment']
    message=next(kw['model'].infer(['offline']))[0].output
    rows=json.loads(message)['extractions']
    return NS(extractions=[NS(extraction_class='event',extraction_text=r['event'],
                               attributes=r['event_attributes'],
                               char_interval=NS(start_pos=0,end_pos=len(r['event']))) for r in rows])


def mock_lib(fn=fake_extract):
    return NS(data=NS(Extraction=NS, ExampleData=NS),extract=fn),object,NS


class GroundedJournal(unittest.TestCase):
    def test_offsets_and_values(self):
        item=event('📌 已于凌晨正式发布。','release.completed',
                   fields=[dict(name='状态',quote='已于凌晨正式发布',value='已发布')])
        raw='  '+item['text']+'\r\nStock received.'
        a,b=classify([item,event('Stock received.','delivery.received')],draft=raw)
        self.assertEqual(a['template'],'发布记录')
        self.assertEqual(a['fields'],{'状态':'已于凌晨正式发布'})
        self.assertEqual(a['event']['fields'][0]['value'],'已发布')
        self.assertEqual(a['event']['fields'][0]['span'],[5,13])
        self.assertEqual(b['event']['span'][0],2)
        self.assertEqual(a['raw']+b['raw'],raw)
        self.assertTrue(bench.grounded(a) and bench.grounded(b))
        self.assertEqual(b['template'],'Received for review')
        item=event('先提及调研，确认调研。','decision.confirmed',
                   facts=[dict(kind='decision',quote='调研',occurrence=2)])
        self.assertEqual(classify([item])[0]['event']['facts'],[[8,10]])
        for n in [None,True,0,-1,3,4,100000]:
            with self.assertRaises(ValueError):
                grounding.locate('aa aa','aa',n)
        self.assertEqual(grounding.locate('aaa','aa',2),[1,3])

    def test_refuse_bad_metadata(self):
        raw='Scheduled.'
        item=event(raw)
        for fields in ([{}],[dict(name='a',quote='fake')],[dict(name='a',quote=raw,value='')],
                       [dict(name='a',quote=raw)]*2,{},[None],[{}]*9):
            with self.assertRaises(ValueError):
                classify([dict(item,fields=fields)])
        for change in [dict(event_type=4),dict(stage='held.extra'),dict(event_type='untrusted'),
                       dict(refs=[0]),dict(evidence=''),dict(evidence='outside'),
                       dict(facts=[dict(kind='decision',quote=raw)]),
                       dict(event_type='note',stage='unspecified',facts=[dict(kind='todo',quote=raw)])]:
            with self.assertRaises(ValueError):
                classify([dict(item,**change)])
        with self.assertRaises(ValueError):
            classify([item],'bad')
        with self.assertRaises(ValueError):
            classify([])
        note=dict(event('Nothing yet.','note.unspecified'),evidence='')
        self.assertEqual(classify([note])[0]['template'],'')
        s=model(wire([item],'light'))
        s.opt=lambda key,default:default
        data=dict(version=3,draft=raw,projects=[],selected='')
        from tests.review_fixture import reader
        with patch('backend.runtime_agent.run_hermes',reader):
            result=entry.suggest(s,data)
            self.assertEqual(result['items'][0]['event']['type'],'meeting')
            self.assertEqual(s.chat.call_count,1)
            s.chat.side_effect=['{}',json.dumps(wire([item],'light'))]
            with self.assertRaises(ValueError):
                entry.suggest(s,data)
            self.assertEqual(s.chat.call_count,2)

    def test_history(self):
        row=dict(p='Bay',title='Review',body='',day='2026-03-01',
                 organised=dict(corrected=True,template='Standup',event=dict(type='meeting',stage='held')))
        h=entry.recall([row],'Review',['Bay'],'Bay')
        item=event('Review booked.',template='Standup',refs=[1])
        self.assertEqual(classify([item],history=h,selected='Bay')[0]['template'],'Meeting scheduled')
        item.update(stage='held')
        self.assertEqual(classify([item],history=h,selected='Bay')[0]['template'],'Standup')
        other=event('Harvest log.','other.recorded',template='Harvest')
        self.assertEqual(classify([other])[0]['template'],'Harvest')

    def test_optional_adapter(self):
        item=event('Team meeting scheduled.')
        with patch.object(adapter,'library',return_value=mock_lib()):
            self.assertEqual(classify([item],'langextract'),classify([item]))
            with self.assertRaises(ValueError):
                classify([item],'langextract',draft='x'+item['text'])
            for raw in [{},dict(extractions=[{}]),dict(extractions=[dict(event=5,event_attributes={})])]:
                with self.assertRaises(ValueError):
                    adapter.extract(model(raw),dict(draft='x',projects=[],selected=''),[])
        for err in [RuntimeError(), KeyError()]:
            with patch.object(adapter,'library',return_value=mock_lib(Mock(side_effect=err))):
                with self.assertRaises((RuntimeError,ValueError)):
                    classify([item],'langextract')
        def many(**kw):
            next(kw['model'].infer(['a','b']))
        with patch.object(adapter,'library',return_value=mock_lib(many)):
            with self.assertRaises(ValueError):
                classify([item],'langextract')
        with patch.dict('sys.modules',{'langextract':None}):
            with self.assertRaises(RuntimeError):
                adapter.library()

    def test_budget_and_replay(self):
        samples=bench.corpus()
        complete=bench.corpus(True)
        self.assertEqual((len(samples),len(complete)),(36,144))
        self.assertEqual(len({r.draft for r in complete}),144)
        self.assertEqual(set(x for r in complete for x in r.expected)-set(grounding.LABELS),set())
        self.assertTrue(set(samples).issubset(complete))
        import threading
        class Invalid:
            budget=125
            options={'MODEL_NAME':'offline'}
            calls=0
            lock=threading.Lock()
            def __call__(self,*_):
                with self.lock:
                    self.calls+=1
                return '{}'
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(StringIO()), \
                patch.object(adapter,'library',return_value=mock_lib()):
            folder=Path(tmp)/'run'
            report=bench.run(folder,Invalid())
            self.assertEqual(report['requests'],125)
            rows=[json.loads(x) for x in (folder/'trace.jsonl').read_text(encoding='utf-8').splitlines()]
            self.assertEqual(len({(r['key'],r['engine']) for r in rows}),108)
            self.assertEqual(sum(r['calls']==2 for r in rows),17)
            self.assertEqual(bench.replay(folder)['light']['valid'],0)
            with self.assertRaises(ValueError):
                bench.summary(rows+rows[:1],samples)
            with self.assertRaises(ValueError):
                bench.run(folder,Invalid(),full=True)
            with self.assertRaises(FileExistsError):
                bench.run(folder,Invalid())

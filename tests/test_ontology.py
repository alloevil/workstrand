import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import server
import workstrand as ws

ROOT = Path(__file__).resolve().parents[1]
DAY = '2026-12-08'


class TestOntology(unittest.TestCase):
    def setUp(self):
        self.rows = json.loads((ROOT/'examples/impact.json').read_text(encoding='utf8'))

    def read(self, day=DAY, **kwargs):
        return ws.analyze(self.rows, 'Pilot', day, **kwargs)

    def test_scope_and_evidence(self):
        for field in [{'p':'Other'}, {'demo':True}, {'wiki':True}, {'day':'2027-02-01'}]:
            self.rows.append({**self.rows[1], 'id':'private'+next(iter(field)), 'body':'TODO: SECRET', **field})
        r = self.read(changed='Scope')
        self.assertNotIn('SECRET', json.dumps(r))
        self.assertEqual([v['entity'] for v in r['affected']],['Resource:Checklist','Resource:Launch'])
        self.assertEqual([len(v['via']) for v in r['affected']], [1,2])
        ids = {e['id'] for e in r['entities']}
        for edge in r['edges']:
            self.assertTrue({edge['subject'],edge['object']} <= ids)
            src = edge['source']
            x = next(x for x in self.rows if x['id']==src['note'])
            self.assertIn(src['quote'],x['title']+'\n'+x['body'])
        self.assertEqual(len(r['conflicts']),1)
        self.assertFalse(self.read('2026-12-10')['conflicts'])
        self.assertFalse(self.read('2026-12-07')['conflicts'])

    def test_links(self):
        self.assertEqual(len(self.read()['replacements'][0]['reviewTasks']),1)
        self.rows[1]['closed']=['TODO: Prepare tests for all pages']
        self.assertFalse(self.read()['replacements'][0]['reviewTasks'])
        self.rows[1]['closed']=[]
        self.rows[1]['parent']='new'
        self.assertFalse(self.read()['replacements'][0]['reviewTasks'])
        self.rows[2]['replaces']['quote']='different'
        self.assertFalse(self.read()['replacements'])
        self.assertEqual(self.read()['issues'][0]['reason'],'unverified-replacement')

    def test_stale_and_confirmation(self):
        self.rows[0]['versions']=[{}]
        r=self.read()
        self.assertFalse(r['replacements'])
        self.assertNotIn('Test all pages',json.dumps(ws.agent_context(r)))
        self.rows[0]['decisions'][0].update(state='confirmed',version=2,reviewer='PRIVATE',replacedBy=None)
        facts=ws.agent_context(self.read())
        self.assertIn('Test all pages',json.dumps(facts))
        self.assertNotIn('PRIVATE',json.dumps(facts))
        self.assertGreater(ws.agent_context(self.read(),1)['omitted'],0)

    def test_cycle_and_custom(self):
        self.rows[3]['body']+='\n依赖：Scope | Launch\n关系：Report | quality.uses | Launch'
        r=self.read(changed='Scope')
        self.assertEqual(len(r['affected']),2)
        self.assertEqual(r['issues'][0]['reason'],'undeclared')
        ext=json.loads((ROOT/'examples/quality.json').read_text())
        self.assertEqual(len(self.read(changed='Scope',extension=ext)['affected']),3)
        with self.assertRaises(ValueError):
            self.read(extension=dict(namespace='unsafe',predicates={'call':'exec'}))
        self.assertNotIn('quality.uses',ws.predicates())

    def test_inputs(self):
        with self.assertRaises(ValueError):
            self.read('2026-02-29')
        with self.assertRaises(ValueError):
            self.read(changed='not a record')
        with self.assertRaises(ValueError):
            ws.analyze(self.rows,'*',DAY)
        self.rows[3]['body']+='\nOwner: Fake | 2026-02-29'
        self.assertEqual(self.read()['issues'][0]['reason'],'invalid')

    def test_local(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(server,'DATA',Path(tmp)), patch.object(server,'cfg',{}):
            server.setup()
            server.update(dict(rev=0,rows=self.rows))
            req=dict(rev=1,day=DAY,project='Pilot',changed='Scope')
            with patch.object(server,'chat',side_effect=AssertionError):
                self.assertEqual(server.dispatch('/ontology',req),dict(self.read(changed='Scope'),rev=1))
                self.assertIsNone(server.dispatch('/ontology',dict(req,rev=0)))
                ctx=server.dispatch('/ontology',dict(req,view='context'))
                self.assertIn('dependency',[f['kind'] for f in ctx['facts']])
                with self.assertRaises(ValueError):
                    server.dispatch('/ontology',dict(req,path='data'))
            with server.db() as c:
                self.assertEqual(server.state(c)['rev'],1)


if __name__=='__main__':
    unittest.main()

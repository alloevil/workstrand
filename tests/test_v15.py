"""All inputs are synthetic. No live service or work history is used."""
from itertools import combinations
from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch

from backend import deepfusion as deep
from backend import intelligence as intel
from backend import memory_engine as mem
from backend import owl_bridge as owl
import server as s

def claim(i,label=None):
    return dict(text=label or 'statement '+str(i),refs=[dict(id='n'+str(i),quote='example')])

class FullScan(unittest.TestCase):
    def test_all_pairs(self):
        n=1251
        chunks,stats=deep.plan(dict(items=[claim(i) for i in range(n)]),set(),'P')
        self.assertEqual(stats['pairs'],n*(n-1)//2)
        marks=bytearray(n*n)
        for step in range(stats['total']):
            a,b,_=deep.tile(chunks,step)
            for i,j in ([(k,l) for k in a for l in b] if b else combinations(a,2)):
                marks[i*n+j]+=1
        self.assertEqual(marks.count(1),stats['pairs'])
        self.assertEqual(max(marks),1)
        self.assertEqual(marks[n-1],1)

    def test_excluded(self):
        rows=[claim(1),dict(claim(2),conflict=4),claim(3,'z'*9000),claim(4)]
        _,stats=deep.plan(dict(items=rows),{0},'A')
        self.assertEqual([stats[k] for k in ('oversized','eligible','frozen','total')],[1,1,2,0])

    def test_provenance(self):
        src=[dict(id='n'+str(i),p='P') for i in range(3)]
        rows=[claim(i,'equivalent') for i in range(3)]
        links=[(0,1,'equivalent'),(1,2,'equivalent')]
        out,delta=deep.combine(rows,links,src)
        self.assertEqual((len(out),delta['blocked']),(2,1))
        self.assertEqual(len(deep.combine(rows,links+[(0,2,'equivalent')],src)[0][0]['refs']),3)
        out,delta=deep.combine(rows,links+[(0,2,'conflict')],src)
        self.assertEqual(len(out),3)
        self.assertEqual(out[0]['conflict'],out[2]['conflict'])
        self.assertTrue(deep.incompatible([claim(0,'试验 5 次'),claim(1,'试验 6 次')],{v['id']:v for v in src}))
        self.assertTrue(deep.incompatible([claim(0,'完成'),claim(1,'未完成')],{v['id']:v for v in src}))

class Integration(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        cfg=dict(MODEL_URL='mock',MODEL_NAME='test')
        for ctx in (patch.object(s,'DATA',Path(tmp.name)),patch.object(s,'AUTO',False),
                    patch.object(s,'opt',side_effect=lambda key,default='':cfg.get(key,default))):
            ctx.start()
            self.addCleanup(ctx.stop)
        s.setup()
        self.rows=[dict(id='n'+str(i),p='P',title='entry',body='example',day='2026-12-10') for i in range(34)]
        s.update(dict(rows=self.rows,rev=0))
        sig=intel.signature(s,intel.groups(self.rows)['P'])
        items=[claim(i) for i in range(34)]
        items[0]['text']='before'
        items[-1]['text']='after'
        self.page=dict(items=items,sources={row['id']:dict(day=row['day'],title=row['title'],version=1,digest='x') for row in self.rows})
        with s.db() as c:
            c.execute('INSERT INTO editions VALUES(1,?,?,?,?)',('P',mem.now(),sig,mem.wire(self.page)))
    def call(self,state=None):
        return s.dispatch('/deep-fusion',dict(edition=1,project='P',action='step' if state else 'plan',
                    cursor=state and state['cursor'],run=state and state['run']))
    def test_resume_and_fork(self):
        def chat(system,msg):
            data=json.loads(msg)
            self.assertLessEqual(len(msg),18000)
            ids=[v['id'] for v in data if v['text'] in ('before','after')]
            return mem.wire(dict(groups=[dict(kind='equivalent',ids=ids)] if len(ids)==2 else []))
        with patch.object(s,'chat',side_effect=chat) as api:
            initial=self.call()
            self.assertEqual((api.call_count,initial['total']),(0,3))
            step=self.call(initial)
            self.assertIsNone(self.call(initial))
            s.setup()
            self.assertEqual(self.call(),step)
            with patch.object(s,'chat',return_value='no'):
                with self.assertRaises(ValueError):
                    self.call(step)
            self.assertEqual(self.call(),step)
            while step['cursor']<step['total']:
                step=self.call(step)
            self.assertEqual((step['newEdition'],step['merged'],api.call_count),(2,1,3))
            pages=intel.editions(s,'P')['pages']
            self.assertEqual(pages[1]['items'],self.page['items'])
            self.assertEqual(len(pages[0]['items'][0]['variants']),2)
            self.assertIsNone(self.call())
    def test_revision_race(self):
        def chat(*_):
            s.update(dict(rows=self.rows[:-1],rev=1))
            return '{"groups":[]}'
        with patch.object(s,'chat',side_effect=chat):
            self.assertIsNone(self.call(self.call()))
            self.assertIsNone(self.call())
        with s.db() as c:
            self.assertFalse(c.execute('SELECT cursor FROM deep_runs').fetchall())

class Reasoning(unittest.TestCase):
    def test_encoding(self):
        fragment,names=owl.render([['triple','A','project','a) Import(<https://example.invalid>)']])
        self.assertNotIn('Import(',fragment)
        self.assertEqual(len(names),3)
    def run_engine(self,facts,**options):
        from types import SimpleNamespace
        env=SimpleNamespace(opt=options.get)
        if not owl.installation(env):
            self.skipTest('optional HermiT environment')
        return owl.reason(env,dict(project='A',facts=facts))
    def test_hermit(self):
        rows=[['triple','试点','使用','平台'],['domain','使用','定义域','应用'],['sub','应用','子类','产品'],['inverse','使用','逆关系','支持']]
        result=self.run_engine(rows)
        self.assertEqual(result['status'],'consistent')
        self.assertIn(['试点','rdf:type','产品'],result['facts'])
        self.assertIn(['平台','支持','试点'],result['facts'])
        self.assertEqual(self.run_engine(rows+[['disjoint','应用','互斥','产品']])['status'],'inconsistent')
    def test_qualified_restriction(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/'test.ofn'
            f.write_text('SubClassOf(ObjectSomeValuesFrom(<urn:workstrand:p71> <urn:workstrand:c42>) <urn:workstrand:c43>)')
            result=self.run_engine([['triple','x','q','y'],['type','y','type','B']],OWL_SCHEMA=str(f),OWL_PROJECT='A')
            self.assertIn(['x','rdf:type','C'],result['facts'])

if __name__=='__main__':
    unittest.main()

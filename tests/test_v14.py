from tests.review_fixture import reader
"""Integration tests for evidence retrieval across disjoint windows and isolated diagnostics."""
import json, unittest
from tests.review_fixture import scripted
from unittest.mock import Mock,patch
import acceptance
from backend import fusion

class Bridge(unittest.TestCase):
    def run_case(self,phrases,kind='equivalent',vectors=False,fail=False,different=False):
        s=Mock()
        settings={'FUSION_EMBED':vectors,'EMBED_NAME':'test','EMBED_URL':'test'}
        s.opt=settings.get
        items=[dict(text=t,refs=[dict(id=str(i),quote=t)]) for i,t in enumerate(
            [phrases[0],'zebra',phrases[1],'eagle']+['unused']*77)]
        records=[dict(id=str(i),p='B' if different and i>=2 else 'A',day='2026-12-01') for i in range(len(items))]
        origins=[{1},{2},{2},{1}]+[{1}]*77
        s.chat.side_effect=['{"groups":[]}','{"groups":[]}',TimeoutError() if fail else json.dumps(
            dict(groups=[dict(kind=kind,ids=[0,1])]))]
        with patch.object(fusion,'_windows',return_value=[[0,1],[2,3]]),patch.object(fusion.mem,'embed',return_value=[[1,0],[0,1],[1,0],[0,-1]]) as embed:
            out,r=fusion.reconcile(s,items,origins,records,False)
            self.assertEqual(embed.called,vectors)
        self.assertEqual(r['covered'],4)
        self.assertNotIn('_slot',json.dumps(out))
        self.assertEqual(out[-77:],items[-77:])
        return out,r
    def test_evidence(self):
        rows,r=self.run_case(['checking sample','sample verified'])
        self.assertEqual(r['bridgeHits'],1)
        self.assertEqual([i['id'] for i in rows[0]['refs']],['0','2'])
        self.assertEqual(len(rows[0]['variants']),2)
    def test_semantics(self):
        rows,r=self.run_case(['resolved','fixed'],vectors=True)
        self.assertEqual((r['vectors'],len(rows)),(4,80))
    def test_difference(self):
        rows,r=self.run_case(['rate 90%','rate 95%'])
        self.assertEqual((r['blocked'],len(rows)),(1,81))
        rows,r=self.run_case(['rate 90%','rate 95%'],kind='conflict')
        self.assertEqual(rows[0]['conflict'],rows[2]['conflict'])
    def test_multiwindow_chain(self):
        items={i:dict(text='sample confirmed',refs=[dict(id=str(i),quote='checked sample')]) for i in range(3)}
        records=[dict(id=str(i),p='A',day='2026-12-01') for i in items]
        s=Mock()
        s.opt.return_value=''
        s.chat.return_value='{"groups":[{"kind":"equivalent","ids":[0,1]}]}'
        report=dict(merged=0,conflicts=0,blocked=0)
        fusion._bridge_windows(s,items,{i:i for i in items},[{1},{2},{3}],records,False,report)
        self.assertEqual(report['bridgeHits'],2)
        self.assertEqual(len(items[0]['variants']),3)
        self.assertEqual(len(items[0]['refs']),3)

    def test_project(self):
        rows,r=self.run_case(['checking sample','sample verified'],different=True)
        self.assertEqual((r['bridgeCalls'],len(rows)),(0,81))
    def test_timeout(self):
        rows,r=self.run_case(['checking sample','sample verified'],fail=True)
        self.assertTrue(r['bridgeFailed'])
        self.assertEqual(len(rows),81)
    def test_jev_probe(self):
        import check_jev
        with patch.object(check_jev,'ask',side_effect=[(int(y),15) for _,_,y in check_jev.cases]):
            result=acceptance.jev()
            self.assertTrue(all(result['checks'].values()))
            self.assertEqual(result['medianMs'],15)
        with patch.object(check_jev,'ask',side_effect=TimeoutError()):
            self.assertFalse(acceptance.jev()['checks']['complete'])

    def test_subprocess(self):
        self.assertTrue(all(acceptance.test_host()['checks'].values()))

    def test_lineage(self):
        def page(text,quote,digest):
            return dict(items=[dict(text=text,refs=[dict(id='1',quote=quote)])],sources={'1':{'digest':digest}})
        base=page('done','checked','1')
        self.assertEqual(fusion.lineage(base,base),[])
        self.assertFalse(fusion.lineage(base,page('verified','checked','1'))[0]['changed'])
        self.assertTrue(fusion.lineage(base,page('verified','checked','2'))[0]['changed'])
        self.assertEqual(fusion.lineage(base,page('done','unrelated','1')),[])

    @patch('backend.runtime_agent.run_hermes', reader)
    def test_proposal(self):
        import server as s
        from tempfile import TemporaryDirectory
        from pathlib import Path
        doc=dict(id='d',title='wiki',day='2026-12-01',p='P',wiki=True,body='手工段落')
        note=dict(doc,id='source',wiki=False,body='经验：先做抽检。',title='不发送的标题')
        payload=dict(rev=1,doc='d',paragraph='手工段落',clips=[dict(id='source',quote='先做抽检',version=1)])
        with TemporaryDirectory() as folder,patch.object(s,'DATA',Path(folder)),patch.object(s,'AUTO',False),patch.object(s,'opt',side_effect=lambda k,d='':d),patch.object(s,'chat') as chat:
            s.setup()
            s.update(dict(rev=0,rows=[note,doc]))
            def run(**args):
                return s.dispatch('/wiki-revision',{**payload,**args})['proposal']
            chat.return_value='{"items":[{"text":"建议先抽检","refs":[{"id":"0","quote":"抽检"}]}]}'
            chat.side_effect=scripted(lambda *_:chat.return_value)
            self.assertEqual(run()['refs'],[dict(id='source',version=1,quote='抽检')])
            self.assertNotIn(note['title'],chat.call_args.args[1])
            chat.return_value=chat.return_value.replace('"抽检"','"虚构"')
            self.assertIsNone(run())
            for kw in [dict(rev=0),dict(paragraph='另一个段落'),dict(clips=[dict(id='source',version=2,quote='抽检')])]:
                with self.assertRaises(ValueError):
                    run(**kw)
            s.update(dict(rev=1,rows=[dict(note,p='outside'),doc]))
            with self.assertRaises(ValueError):
                run(rev=2)
            self.assertEqual(chat.call_count,3)
            with s.db() as c:
                self.assertEqual(s.state(c)['rows'][1]['body'],doc['body'])

if __name__=='__main__':
    unittest.main()

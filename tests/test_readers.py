"""Integration test for the installed Hermes package with a loopback-only model."""
import os, sys, threading, tempfile
from unittest.mock import patch
from pathlib import Path
from http.server import HTTPServer
from scripts import bench_agents as fake
import server as s
from tests.test_upgrade import entry

def run():
    mode="hermes"
    with tempfile.TemporaryDirectory() as root, HTTPServer(('127.0.0.1',0),fake.Model) as endpoint:
        threading.Thread(target=endpoint.serve_forever,daemon=True).start()
        cfg=dict(MODEL_URL='http://127.0.0.1:%d/v1/chat/completions'%endpoint.server_port,MODEL_NAME='test',
                 MODEL_KEY='fixture',HERMES_PYTHON=os.getenv('HERMES_PYTHON',sys.executable))
        with patch.object(s,'DATA',Path(root)),patch.object(s,'AUTO',False),patch.object(s,'opt',side_effect=lambda k,d='':cfg.get(k,d)):
            s.setup()
            s.update(dict(rev=0,rows=[entry(1),{**entry(2),'p':'Outside','body':'private hidden facts'}]))
            for fake.query,fake.quote,expected in [('FAQ','常见问题页',1),('Other','不存在',0)]:
                fake.calls.clear()
                result=s.dispatch('/agent',dict(project='FAQ',q='文章',use=True))
                assert result['runtime']=='Hermes Agent',(mode,result['runtime'])
                assert len(result['items'])==expected
                assert len(fake.calls)==2+expected
                from backend.tools import NAMES, PROPOSALS
                expected_tools = {k for k,v in NAMES.items() if v not in PROPOSALS}
                assert {t['function']['name'] for t in fake.calls[0]['tools']} == expected_tools
                assert 'private hidden facts' not in str(fake.calls)
                assert result['steps'][0]['count']==expected
                assert 'ws.read.v1' in str(fake.calls[1]['messages'])
                if not expected:
                    assert not result['items'] and result['records'][0]['id']=='n1'
            print(mode,'scoped tool, citations and rejection OK')
            fake.calls.clear()
            fake.extra_reads=True
            fake.query,fake.quote='FAQ','常见问题页'
            result=s.dispatch('/agent',dict(project='FAQ',q='文章',use=True))
            assert result['runtime']=='Hermes Agent' and not result['fallback'],result
            assert result['items'][0]['refs'][0]['id']=='n1'
            assert len(fake.calls)==4 and not fake.calls[2].get('tools')
            assert 'private hidden facts' not in str(fake.calls)
            assert sum(step['valid'] for step in result['audit'])==2
            assert result['audit'][-1].get('denied')=='read_limit'
            assert 'read_limit' in str(fake.calls[2]['messages'])
            print(mode,'parallel over-budget call denied, earlier evidence preserved')
        endpoint.shutdown()

if __name__ == '__main__':
    run()

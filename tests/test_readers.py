"""Optional integration test. Requires the indicated reader environments."""
import os, sys, threading, tempfile
from unittest.mock import patch
from pathlib import Path
from http.server import HTTPServer
from scripts import bench_agents as fake
import server as s
from tests.test_upgrade import entry

for mode in sys.argv[1:]:
    with tempfile.TemporaryDirectory() as root, HTTPServer(('127.0.0.1',0),fake.Model) as endpoint:
        threading.Thread(target=endpoint.serve_forever,daemon=True).start()
        cfg=dict(MODEL_URL='http://127.0.0.1:%d/v1/chat/completions'%endpoint.server_port,MODEL_NAME='test',
                 MODEL_KEY='fixture',AGENT_RUNTIME=mode,HERMES_PYTHON=os.getenv('HERMES_PYTHON',sys.executable))
        with patch.object(s,'DATA',Path(root)),patch.object(s,'AUTO',False),patch.object(s,'opt',side_effect=lambda k,d='':cfg.get(k,d)):
            s.setup()
            s.update(dict(rev=0,rows=[entry(1),{**entry(2),'p':'Outside','body':'private hidden facts'}]))
            for fake.query,fake.quote,expected in [('FAQ','常见问题页',1),('Other','不存在',0)]:
                fake.calls.clear()
                result=s.dispatch('/agent',dict(project='FAQ',q='文章',use=True))
                assert result['runtime']==('Pi Agent Core' if mode=='pi' else 'Hermes Agent'),(mode,result['runtime'])
                assert len(result['items'])==expected
                assert len(fake.calls)==2
                assert {t['function']['name'] for t in fake.calls[0]['tools']}=={'look_up'}
                assert 'private hidden facts' not in str(fake.calls)
                assert result['steps'][-1]['count']==expected
            print(mode,'scoped tool, citations and rejection OK')
        endpoint.shutdown()

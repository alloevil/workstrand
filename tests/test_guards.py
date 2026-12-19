"""Negative controls for misleading evidence and non-testing assertions."""
import random
import unittest
from tests.coverage_map import has_assertion, validate_browser, entries, mapping, read, SCENARIOS


class GuardChecks(unittest.TestCase):
    def test_loopback_launch_without_name_lookup(self):
        """A disposable HTTP fixture must bind a local OS-assigned port without DNS."""
        import tempfile
        from pathlib import Path
        from tests.test_service import launch

        prelude = """
import socket, sys
def unexpected_lookup(*args, **kwargs):
    raise AssertionError('Loopback fixture attempted a name lookup')
socket.getfqdn = unexpected_lookup
def check_bind(event, args):
    if event == 'socket.bind' and args[1] != ('127.0.0.1', 0):
        raise AssertionError('Expected ephemeral loopback bind')
sys.addaudithook(check_bind)
"""
        fixture = """
import http.server, json
class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps([self.path, self.server.socket.getsockname(), HOST]).encode())
http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler).serve_forever()
"""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root/'portable.py').write_text(fixture, encoding='utf-8')
            with launch(root, prelude) as call:
                route, (address, port), host = call('/probe')
            self.assertEqual(route, '/probe')
            self.assertEqual(address, '127.0.0.1')
            self.assertGreater(port, 0)
            self.assertEqual(host, f'127.0.0.1:{port}')

    def test_portable_runtime_imports_in_isolation(self):
        """Catch missing runtime modules without fetching the Windows interpreter."""
        import subprocess
        import sys
        import shutil
        import tempfile
        from pathlib import Path
        from scripts import build_portable as portable

        with tempfile.TemporaryDirectory() as temp:
            for name in portable.files:
                if name.endswith(('.py','.json')):
                    dst=Path(temp)/name
                    dst.parent.mkdir(parents=True,exist_ok=True)
                    shutil.copyfile(portable.BASE/name,dst)
            # -I and -S prevent checkout files and installed extras masking missing modules.
            result=subprocess.run([sys.executable,'-I','-S','-B','-c',
                                   "import sys; sys.path.insert(0,'.'); import server, workstrand"],
                                  cwd=temp,capture_output=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr.decode('utf-8','replace'))

    def test_core_review_contract(self):
        from scripts import work_memory_docs as review
        design = review.read('docs/WORK_MEMORY_DESIGN.zh-CN.md')
        core = review.model()['core']
        self.assertEqual([m['id'] for m in core['modules']],
                         ['temporal', 'ontology', 'evidence', 'wiki', 'retrieval'])
        self.assertEqual([s[0] for s in core['phases']], ['P' + str(n) for n in range(6)])
        self.assertEqual(len(core['objects']), 8)
        self.assertEqual(len(core['layers']), 3)
        self.assertEqual({r for m in core['modules'] for r in m['refs']}, set(review.TRACE))
        for m in core['modules']:
            self.assertTrue(m['current'] and m['target'] and m['criteria'] and m['refs'])
        for before, after in [('### 时态记忆 · Temporal Memory', '### 时态记忆'),
                              ('关联需求 R4', '关联需求 R99'), ('| P3 |', '| P2 |'),
                              ('| Revision |', '| Evidence |'), ('已有基础 ', '原型 ')]:
            with self.subTest(before=before), self.assertRaises(ValueError):
                review.core_model(design.replace(before, after))

    def test_validation_snapshot(self):
        from scripts import work_memory_docs as review
        from tests import core_eval, retrieval_eval
        data=review.model()
        groups={g['key']:g for g in data['validation']}
        self.assertEqual({r['id'] for key in 'XLY' for r in groups[key]['rows']},
                         {c['id'] for c in retrieval_eval.cases})
        self.assertEqual([r['title'] for r in groups['real']['rows']],[c[0] for c in core_eval.CASES])
        self.assertEqual(set(groups['judge']['checks']),{c[0] for item in data['items'] for c in item['scenarios']})
        self.assertEqual(len(groups['flow']['rows']),11)
        self.assertTrue(all(r['expected'] and r['action'] for g in groups.values() for r in g['rows']))

    def test_design_history(self):
        from scripts import work_memory_docs as review
        data = review.model()
        history = data['history']
        self.assertEqual((history['baseline'], history['previous'], history['current']),
                         ('9c063d75342b', 'V1', 'V2'))
        self.assertEqual(data['docs'][2], review.read('docs/WORK_MEMORY_DESIGN.v1.zh-CN.md'))
        self.assertEqual(data['docs'][1], review.read('docs/WORK_MEMORY_DESIGN.zh-CN.md'))
        decisions = history['decisions']
        self.assertEqual([d['id'] for d in decisions], ['D%02d' % i for i in range(1, 9)])
        self.assertEqual({cid for d in decisions for cid in d['cases']},
                         {c[0] for item in data['items'] for c in item['scenarios']})
        for d in decisions:
            self.assertTrue(all(d[k] for k in ('before', 'after', 'why', 'verify', 'phase')))
        self.assertIn('R3-06', decisions[0]['cases'])
        self.assertIn('R7-04', decisions[-1]['cases'])
        for old, new in [('R3-06', 'R3-99'), ('### D02', '### D01'), ('验证方法 ', '缺失 '),
                         ('阶段 P0', '阶段 P9'), ('模块 temporal', '模块 unknown')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                review.design_history(data['docs'][1].replace(old, new), data['docs'][2], data['items'])
        with self.assertRaises(ValueError):
            review.design_history(data['docs'][1], data['docs'][2] + 'x', data['items'])

    def test_review_baseline(self):
        from scripts import work_memory_docs as review
        page = review.PAGE.read_text(encoding='utf-8')
        product = review.read('docs/WORK_MEMORY_PRD.zh-CN.md')
        review.check_baseline(product, page)
        with self.assertRaises(ValueError):
            review.check_baseline(product.replace('预览不写数据库', '预览允许写数据库'), page)
        with self.assertRaises(ValueError):
            review.check_baseline(product, page.replace('准备再看看，今天没定。', '已确定采购。'))

    def test_review_external_fixture_lifecycle(self):
        from pathlib import Path
        import tempfile
        from unittest.mock import patch
        from tests import review_eval as bench
        import server as s

        with tempfile.TemporaryDirectory() as root, patch('shutil.which',return_value='sag.exe'), \
                patch('subprocess.run') as cli, patch.object(s,'opt',dict(DRAFT_MEMORY=True,
                MODEL_URL='mock',MODEL_NAME='mock').get):
            def answer(prompt,payload):
                import json
                data=json.loads(payload)
                if 'draft' in data:
                    return s.dump(dict(items=[dict(text=data['draft'], evidence=data['draft'],facts=[])]))
                return s.dump(dict(items=[]))
            cli.return_value.returncode=0
            cli.return_value.stdout='synthetic'
            result=bench.experiment(bench.CASES[0],'sag-text',answer,Path(root))
            commands=[call.args[0] for call in cli.call_args_list]
            self.assertEqual([c[1] for c in commands],['add','-F','remove'])
            self.assertEqual(len({c[-1] for c in commands}),1)
            self.assertTrue(Path(commands[0][-1]).resolve().is_relative_to(Path(root).resolve()))
            self.assertTrue(result['sag_context'])
            self.assertFalse(Path(commands[0][-1]).exists())
            cli.reset_mock()
            result=bench.experiment(bench.CASES[4],'sag-text',answer,Path(root))
            self.assertFalse(result['sag_context'])
            cli.assert_not_called()

    def test_vacuous(self):
        for target,source in [
            ('test.js','assert.ok(true)'),('test.mjs','assert.equal(1,1)'),
            ('test.js','assert.deepEqual(rows,rows)'),('test.js','// assert.ok(rows.length)'),
            ('test.py#test_it','def test_it(): assert True'),
            ('test.py#test_it','def test_it(): assert 1 == 1'),
            ('test.py#test_it','def test_it(): self.assertEqual(rows,rows)'),
            ('test.py#test_it','def test_it(): self.assertTrue(True)')]:
            with self.subTest(source=source):
                self.assertFalse(has_assertion(target,source))

    def test_empty_actions(self):
        names=mapping(read('docs/COVERAGE.md'))
        pages=[[w,k,names['page.'+k][0]] for w in [1366,390] for k in entries()['page']]
        order=pages[:10]
        random.Random(1214).shuffle(order)
        demo=[e for _,_,label in order for e in [['navigate',label],['click','demo'],['click','demo']]]
        for action in ([],['reload','']):
            with self.subTest(action=action):
                report=dict(engine='chromium',seed=1214,errors=[],pages=pages,demo=demo,
                            workspace=[action]*60,dialogs={k:v.split() for k,v in SCENARIOS.items()})
                with self.assertRaises(AssertionError):
                    validate_browser(report,'chromium',1214,60)

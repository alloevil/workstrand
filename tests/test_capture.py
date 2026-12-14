import json
from pathlib import Path
import subprocess
import unittest
from backend.capture import evidence
from workstrand import analyze


class CaptureTest(unittest.TestCase):
    def test_web_parity(self):
        fixture = Path(__file__).resolve().parents[1] / 'examples/work-month.json'
        rows = [dict(title='', body=e['text']) for e in json.loads(fixture.read_text('utf-8'))['entries']]
        ai = dict(title='', body='Ship blue then call Pat', knowledge=dict(
            decision=['Ship blue'], todo=['call Pat', 'fiction']))
        rows.extend([ai, dict(ai, corrections=[dict(text='call Pat', kind='')]),
                     dict(ai, knowledge=None, closed=['call Pat']),
                     dict(ai, knowledge=dict(todo=['Ship blue'], decision=['Ship blue then']))])
        code = """
        const {extract}=require('./src/ontology')
        const rows=JSON.parse(require('fs').readFileSync(0,'utf8'))
        console.log(JSON.stringify(rows.map(x=>extract(x).items.map(i=>[i.v,i.k,i.origin]))))
        """
        web = subprocess.check_output(['node', '-e', code], input=json.dumps(rows).encode(), cwd=fixture.parents[1])
        self.assertEqual(json.loads(web), [[list(v) for v in dict.fromkeys(evidence(x)) if v[1]] for x in rows])

    def test_report(self):
        case = dict(id='e', p='Pilot', day='2026-12-01', time='10:00', title='Review',
                    body='暂时放弃工艺生成，优先推进智能审图，下周约示例科技交流。')
        report = analyze([case], 'Pilot', case['day'])
        self.assertEqual([d['state'] for d in report['decisions']], ['pending', 'pending'])
        self.assertEqual(report['tasks'][0]['source']['quote'], '下周约示例科技交流')
        model = dict(case, body='Ship blue then call Pat', knowledge={
            'decision': ['Ship blue'], 'todo': ['call Pat', 'fiction']})
        report = analyze([model], 'Pilot', case['day'])
        self.assertEqual(report['tasks'][0]['origin'], 'model')
        self.assertEqual(report['decisions'][0]['state'], 'pending')
        self.assertEqual(len(report['tasks']), 1)


if __name__ == '__main__':
    unittest.main()

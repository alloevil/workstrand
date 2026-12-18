"""A private retrieval report must preserve every historical result outside R3-09 and X/L/Y."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import v2_cases as cases, work_memory_docs as review


class ReviewExport(unittest.TestCase):
    def test_only_retrieval_refreshes(self):
        original=json.loads(json.dumps(review.model()))
        files=[review.PAGE,review.ROOT/'docs/V2_CASES.json',review.ROOT/'docs/DIAGNOSTIC_CASES.json']
        before=[p.read_bytes() for p in files]
        with TemporaryDirectory() as folder, patch('socket.socket.connect',side_effect=AssertionError('network')):
            path=Path(folder)/'review.html'
            version=cases.offline_review(path)
            page=path.read_text(encoding='utf-8')
        self.assertEqual([p.read_bytes() for p in files],before)
        data=json.loads(page.split(review.START)[1].split(review.END)[0])
        self.assertEqual(data.pop('version'),version)
        self.assertIn('其他结果均为历史快照',page)
        self.assertNotIn('独立检索集',page)
        self.assertIn('历史快照 · 未复测',page)
        review.check_baseline(data['docs'][0],page)
        groups={g['key']:g for g in data['validation']}
        rows={r['id']:r for key in 'XLY' for r in groups[key]['rows']}
        self.assertEqual(set(rows),{c['id'] for c in cases.search.cases})
        self.assertEqual(rows['L09']['result'],'仅相关线索')
        self.assertIn('不能认定已投诉',rows['L09']['detail'])
        self.assertIn('额外候选待复核',groups['judge']['checks']['R3-09'])
        for key in 'XLY':
            self.assertIn('历史回放',groups[key]['note'])
            self.assertIn('当前索引',groups[key]['note'])
        for item in (original,data):
            item['validation']=[g for g in item['validation'] if g['key'] not in ('X','L','Y')]
            del item['validation'][0]['checks']['R3-09']
        self.assertEqual(data,original)

    def test_failed_replay_is_visible(self):
        current=cases.search.repository()
        past=cases.search.repository(historical=True)
        self.assertEqual(cases.retrieval_status([current,current]),'未完成')
        sample=next(row for row in past['details'] if row['id']=='X02')
        sample['score']['recall']=0
        with patch.object(cases.search,'repository',side_effect=[current,past]):
            groups,status=cases.retrieval_groups()
        self.assertEqual(status,'有漏召')
        self.assertEqual(next(r for r in groups[0]['rows'] if r['id']=='X02')['result'],'需排查')

    def test_no_overwrite(self):
        with self.assertRaises(ValueError):
            cases.offline_review(review.PAGE)
        with TemporaryDirectory() as folder:
            out=Path(folder)/'existing.html'
            out.write_bytes(b'old')
            with self.assertRaises(FileExistsError):
                cases.offline_review(out)
            self.assertEqual(out.read_bytes(),b'old')
            with self.assertRaises(ValueError):
                cases.offline_review(out.with_suffix('.json'))

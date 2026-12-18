"""Validate fixtures against the actual historical database view without contacting a model."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from backend.work_memory import Scope
from tests import blind_quality as b
from tests.workweek import scenarios


class WorkweekTest(unittest.TestCase):
    def test_single_clock_change(self):
        tasks, _ = scenarios()
        a, c = tasks[:2]
        self.assertNotEqual(a['cutoff'], c['cutoff'])
        for field in ['project','question','valid','recorded']:
            self.assertEqual(a[field],c[field])
        def rows(task):
            return [dict(row,id=None) for row in task['records']]
        self.assertEqual(rows(a),rows(c))

    def test_views(self):
        tasks, labels = scenarios()
        def inspect(path, data):
            if path == '/agent':
                rows = Scope.parse(data).read(b.s, data['rev'])
                return {r['id'] for r in rows}
            self.assertEqual(path, '/synthesis')
            return set(data['ids'])
        ids = set()
        for task in tasks:
            tag = task['tag']
            with self.subTest(case=tag), TemporaryDirectory() as tmp, patch.object(
                    b.s,'DATA',Path(tmp)), patch.object(b.s,'MODE','sqlite'), patch.object(
                    b.mem,'now',return_value=b.instant('2026-01-01')) as clock, patch.object(
                    b.s,'dispatch',side_effect=inspect):
                b.s.setup()
                actual = b.execute(task,clock)
                wanted = {r['id'] for r in task['records']}
                self.assertFalse(wanted & ids)
                ids.update(wanted)
                self.assertEqual(actual, wanted - set(labels[tag]['forbidden']))
                self.assertNotIn('criteria',task)
                self.assertNotIn('facts',task)

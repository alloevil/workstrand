"""Negative controls for misleading evidence and non-testing assertions."""
import random
import unittest
from tests.coverage_map import has_assertion, validate_browser, entries, mapping, read, SCENARIOS


class GuardChecks(unittest.TestCase):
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

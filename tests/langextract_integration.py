"""Full offline integration check using the actual optional LangExtract library."""
import json
import unittest
from unittest.mock import patch

from tests import extraction_eval as bench
from tests.test_grounding import event, wire
from tests.test_journal_eval import fixtures, reply
from tests.extraction_cases import LABELS
from tests import template_eval as contrasts


def control(case, engine):
    if case.group=='original':
        items=json.loads(reply(case.key,fixtures()[case.key]))['items']
    else:
        if case.group=='lifecycle':
            label=LABELS[case.expected[0]][int('-en-' in case.key)].split('|')[0]
            refs=[]
        else:
            example=contrasts.ALL[case.key]
            label=example.aliases[0]
            refs=[1] if label and label==example.preferred else []
        items=[dict(text=case.draft,template=label,evidence=case.draft,refs=refs)]
    if engine!='legacy':
        values=[]
        for item,pair in zip(items,case.expected):
            values.append(dict(event(item['text'],pair),**item))
        items=values
    return json.dumps(wire(items,engine),ensure_ascii=False)


class Official(unittest.TestCase):
    def test_corpus(self):
        # Verify the actual library's prompt rendering, parser and alignment without a provider.
        with patch('socket.create_connection',side_effect=AssertionError('Unexpected network')):
            for case in bench.corpus(True):
                for engine in bench.ENGINES:
                    with self.subTest(key=case.key,engine=engine):
                        result=bench.measure(case,engine,lambda *_:control(case,engine))
                        self.assertNotIn('error',result)
                        self.assertEqual(len(result['replies']),1)
                        self.assertEqual(''.join(x['raw'] for x in result['items']),case.draft)
                        if engine!='legacy':
                            self.assertTrue(result['joint'] and result['grounding'])

    def test_official_context(self):
        case=next(c for c in bench.corpus() if c.key=='zh-24-b')
        calls=[]
        def capture(instruction, prompt):
            calls.append(prompt)
            return control(case,'langextract')
        row=bench.measure(case,'langextract',capture)
        self.assertEqual(len(calls),1)
        self.assertIn('工坊议事簿',calls[0])
        self.assertIn(case.draft,calls[0])
        self.assertNotIn('zh-24-b',calls[0])
        self.assertTrue(row['items'][0]['sources'])
        self.assertTrue(row['template'])


if __name__=='__main__':
    unittest.main()

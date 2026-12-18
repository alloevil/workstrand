import unittest
from scripts import parallel_review as p
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch


def take(root):
    broker = p.SharedBroker(root, 'fake')
    broker.limit = 3
    with patch.object(p.time, 'sleep'):
        try:
            return broker.reserve()
        except ValueError:
            return None


class ParallelTest(unittest.TestCase):
    def test_shared_limit_and_stop(self):
        ctx = p.mp.get_context('spawn')
        sync = ctx.Lock(), ctx.Value('d',0), ctx.Event(), ctx.Value('i',0)
        with TemporaryDirectory() as tmp, p.ProcessPoolExecutor(
                2, mp_context=ctx, initializer=p.initialize, initargs=sync) as pool:
            root = Path(tmp)
            values = list(pool.map(take, [root]*12))
            self.assertEqual(sorted(filter(None, values)), [1,2,3])
            self.assertEqual(values.count(None), 9)
            self.assertGreater(sync[1].value, 0)
            sync[2].set()
            self.assertIsNone(pool.submit(take, root/'attempts').result())

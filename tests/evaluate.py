"""Explicit, bounded API runs on repository fixtures only. No app workspace required."""
import argparse
import json
import os
import time
import threading
from contextlib import contextmanager
import urllib.error
import urllib.request
from urllib.parse import urlsplit
from unittest.mock import patch

import server
# Keep a direct reference to the HTTP transport. The evaluator replaces
# server.chat while exercising extraction and independent reviews.
from server import chat as request_chat
from tests import claim_eval, work_eval


NVIDIA = 'https://integrate.api.nvidia.com/v1/chat/completions'


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class Remote:
    def __init__(self, env, rpm, budget):
        endpoint = env.get('WS_EVAL_URL', NVIDIA)
        parsed = urlsplit(endpoint)
        key = env.get('WS_EVAL_KEY') or (env.get('NVIDIA_API_KEY') if endpoint == NVIDIA else None)
        name = env.get('WS_EVAL_MODEL')
        if (not key or not name or parsed.scheme != 'https' or not parsed.hostname or parsed.query
                or parsed.fragment or parsed.username is not None or not parsed.path.endswith('/chat/completions')):
            raise ValueError('Set an HTTPS chat completions endpoint, model and matching evaluation key')
        self.options = dict(MODEL_URL=endpoint, MODEL_NAME=name, MODEL_KEY=key)
        self.opener = urllib.request.build_opener(NoRedirect())
        self.calls = 0
        self.budget = budget
        self.interval = 60/rpm
        self.next_at = 0
        self.lock = threading.Lock()

    @contextmanager
    def session(self):
        # One isolated CLI process, one provider. Install the test transport once
        # around all workers so overlapping requests never restore each other's mocks.
        with patch.object(server, 'opt', self.options.get), patch.object(urllib.request, 'urlopen', self.opener.open):
            yield self._send

    def __call__(self, instruction, payload):
        with self.session() as send:
            return send(instruction, payload)

    def _send(self, instruction, payload):
        with self.lock:
            if self.calls >= self.budget:
                raise RuntimeError('Request budget exhausted')
            time.sleep(max(0, self.next_at-time.monotonic()))
            self.calls += 1
            self.next_at = time.monotonic()+self.interval
        try:
            return request_chat(instruction, payload)
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f'HTTP {exc.code}') from None
        except Exception as exc:
            raise RuntimeError(type(exc).__name__) from None


def offline():
    dev, holdout = work_eval.corpus('dev'), work_eval.corpus('holdout')
    assert len(dev) == 400 and len(holdout) == 125
    assert not {c.domain for c in dev}.intersection(c.domain for c in holdout)
    assert set(dev+holdout) == set(work_eval.corpus())
    tasks = work_eval.evaluate(dev+holdout)
    reopen = work_eval.evaluate(work_eval.reopen_cases())
    claims = claim_eval.evaluate(claim_eval.examples())
    assert tasks['exact_matches'] == 525, tasks['failures'][:5]
    assert reopen['exact_matches'] == 50 and reopen['closed_controls'] == 25
    assert reopen['reopen_recall'] == 1 and reopen['false_reopen_rate'] == 0
    assert claims['passed'], claims
    print(json.dumps(dict(mode='scripted-contract', live_model_measured=False,
                          tasks=tasks, unchanged_without_inference=525, reopen=reopen, claims=claims)))
    return tasks, claims


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true')
    parser.add_argument('--suite', choices=('tasks', 'reopen', 'claims'), default='tasks')
    parser.add_argument('--split', choices=('dev', 'holdout', 'all'), default='dev')
    parser.add_argument('--start', type=int, default=0, help='Zero-based case or claim batch offset')
    parser.add_argument('--limit', type=int, default=5, help='Cases or claim batches')
    parser.add_argument('--rpm', type=int, default=6, help='Maximum request rate')
    args = parser.parse_args(argv)
    if not args.live:
        offline()
        return
    tasks = args.suite != 'claims'
    if args.suite == 'reopen':
        data = work_eval.reopen_cases()
    else:
        data = work_eval.corpus(args.split) if tasks else claim_eval.examples()
    if not (0 <= args.start < len(data) and 1 <= args.limit <= len(data) and 1 <= args.rpm <= 60):
        parser.error('Invalid start, limit or request rate for the selected suite')
    subset = data[args.start:args.start+args.limit]
    try:
        budget = sum(5 if c.starts_done else 3 for c in subset) if tasks else len(subset)
        remote = Remote(os.environ, args.rpm, budget)
    except ValueError as exc:
        parser.error(str(exc))
    try:
        result = work_eval.evaluate(subset, remote) if tasks else claim_eval.evaluate(subset, remote)
    except RuntimeError as exc:
        raise SystemExit(f'Aborted after {remote.calls} request(s) ({exc}). No score.') from None
    print(json.dumps(dict(mode='live', suite=args.suite, split=args.split if args.suite == 'tasks' else None,
                          start=args.start, next_offset=args.start+len(subset), total=len(data),
                          calls=remote.calls, result=result)))
    if result.get('failures') or result.get('passed') is False:
        raise SystemExit(1)


if __name__ == '__main__':
    main()

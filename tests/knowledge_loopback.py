"""Browser → local service → SQLite → Hermes → Wiki → SAG → verified answer.

Run as a standalone process with HERMES_PYTHON and Playwright Chromium.
The model and SAG CLI are deterministic, local fixtures. Only synthetic data.
"""
from contextlib import ExitStack
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
from unittest.mock import patch

from playwright.sync_api import sync_playwright, expect

import server as s
from tests.loopback_http import LocalModel

QUESTION = 'How long does warm-up take?'
FACT = '预热时长为18分钟。'
TODO = '明天复核温度曲线。'
PROJECT = 'Pine'


def tool(name, **args):
    return dict(role='assistant', content=None, tool_calls=[dict(
        type='function', index=0, id='fixture_' + name,
        function=dict(name=name, arguments=s.dump(args)))])


def answer(**data):
    return dict(role='assistant', content=s.dump(data))


class Fixture(LocalModel):
    def respond(self, request):
        messages = request['messages']
        text = next(m['content'] for m in messages if m['role'] == 'user')
        data, _ = json.JSONDecoder().raw_decode(text[text.index('{'):])
        replies = [json.loads(m['content']) for m in messages if m['role'] == 'tool']
        if 'record' in data:
            assert not request.get('tools') and TODO in data['record']
            return answer(summary=FACT, todo=[TODO], taskUpdates=[])
        if 'claims' in data:
            assert not request.get('tools') and 'SAG_FIXTURE' not in text
            assert len(data['claims']) == 1 and data['claims'][0]['refs'][0]['quote'] == FACT
            response = dict(verdicts=[dict(index=0, verdict='supported')])
            if data.get('question'):
                assert data['question'] == QUESTION
                response.update(coverage=[dict(part=QUESTION, indices=[0])])
            self.server.reviews.append((data.get('question'), data['claims'][0]['refs'][0]['id']))
            return answer(**response)

        row, = data['records']
        if 'scope' in data:
            assert data['scope'] == PROJECT and FACT in row['body']
        elif row['id'] == 'external:sag':
            marker, hint = row['body'].split()
            assert marker == 'SAG_FIXTURE' and hint == '预热时长' and FACT not in text
            if not replies:
                return tool('look_up', query=hint)
            row, = replies[0]['records']
            if len(replies) == 1:
                return tool('check_evidence', id=row['id'])
            assert 'external' in replies[-1]['issues']
        else:
            assert not data['previousQuestions'] and 'SAG_FIXTURE' not in text
            if not replies:
                return tool('check_evidence', id=row['id'])
            assert not replies[-1]['issues']
        assert FACT in row['body']
        return answer(items=[dict(text=FACT, refs=[dict(id=row['id'], quote=FACT)])])


def start(stack, http):
    stack.enter_context(http)
    thread = threading.Thread(target=http.serve_forever, daemon=True)
    thread.start()
    stack.callback(thread.join)
    stack.callback(http.shutdown)


def exercise(page, registry, reviews):
    base = 'http://' + s.HOST
    errors = []
    page.on('pageerror', lambda exc: errors.append(str(exc)))
    page.set_default_timeout(120000)
    page.goto(base)
    with page.expect_response(base + '/save') as saved:
        page.locator('#note').fill(f'#{PROJECT} 试制记录\n{FACT}\n{TODO}')
        page.locator('#note').press('Control+Enter')
    initial = saved.value.json()
    assert initial['pending'] == 1 and initial['rev'] == 1
    note, = initial['rows']
    assert note['p'] == PROJECT and not note.get('knowledge')
    key = note['id']
    print('Saved one journal record through the browser', flush=True)

    def post(path, data):
        result = page.request.post(base + path, data=data, headers={'Origin': base})
        assert result.ok, (path, result.status)
        return result.json()

    deadline = time.monotonic() + 200
    while True:
        state = page.request.get(base + '/state').json()
        assert not state['failed'], 'Automatic extraction failed'
        editions = post('/editions', dict(project=PROJECT))
        assert editions['status'] != 'failed', 'Automatic Wiki failed'
        if not state['pending'] and editions['status'] == 'ready':
            break
        assert time.monotonic() < deadline, 'Automatic workers did not finish'
        time.sleep(.5)

    assert state['rows'][0]['knowledge']['todo'] == [TODO]
    task, = post('/core', dict(tool='task.list', scope=dict(project=PROJECT, rev=1)))['result']
    assert task['id'] == key and not task['closed']
    wiki, = editions['pages']
    assert wiki['current'] and wiki['sources'][key]['version'] == 1
    assert wiki['dependencies'] and wiki['items'][0]['refs'][0]['quote'] == FACT
    assert reviews == [(None, key)]
    source, = post('/core', dict(tool='wiki.sources', args=dict(query='预热时长'),
                                scope=dict(project=PROJECT, rev=1)))['result']
    assert source['id'] == key and source['body'] == note['body']
    print('Automatic extraction, open task and reviewed Wiki verified', flush=True)

    page.reload()
    page.get_by_role('button', name='Agent 助手', exact=True).first.click()
    page.locator('#q').fill(QUESTION)
    page.get_by_label('使用内网模型', exact=True).check()
    page.get_by_label('SAG', exact=True).check()
    page.get_by_label('仅本次允许模型读取 SAG 摘录').check()
    with page.expect_response(base + '/agent') as discovery:
        page.locator('#q').press('Enter')
    found = discovery.value.json()
    assert not found['items'] and found['delivery'] == 'candidates' and not found['fallback'], found
    assert [step['phase'] for step in found['audit']] == ['discover', 'challenge']
    card, = found['candidates']
    assert card['id'] == key and card['p'] == PROJECT and card['sourceVersion'] == 1
    assert not registry.exists()
    operations = registry.with_suffix('.operations')
    trace = [json.loads(line) for line in operations.read_text(encoding='utf8').splitlines()]
    assert [op for op, _ in trace] == ['check', 'add', 'check', 'query', 'check', 'remove', 'check']
    assert not any(Path(directory).exists() for _, directory in trace)
    print('SAG indexed, queried and removed. Candidate held for confirmation', flush=True)

    before_confirmation = len(reviews)
    with page.expect_response(base + '/agent') as confirmation:
        page.locator('.candidateRecords button').click()
    verified = confirmation.value.json()
    assert verified['delivery'] == 'answered' and not verified['fallback'], verified
    assert verified['coverage'] == 'reported' and not verified['missing']
    assert verified['audit'][0]['phase'] == 'challenge'
    item, = verified['items']
    ref, = item['refs']
    assert item['text'] == FACT and ref['id'] == key and ref['quote'] == FACT
    assert reviews[before_confirmation:] == [(QUESTION, key)]
    expect(page.get_by_role('button', name='另存为 Wiki', exact=True)).to_be_visible()
    page.locator('.proof button.cite').filter(has_text=FACT).click()
    expect(page.locator('#modal')).to_contain_text(note['title'])
    expect(page.locator('#modal')).to_contain_text(TODO)
    assert len(operations.read_text(encoding='utf8').splitlines()) == len(trace)
    assert page.request.get(base + '/state').json() == state
    assert not errors, errors
    print('Confirmed original produced a reviewed answer without another SAG call or write', flush=True)


def main():
    with ExitStack() as stack:
        temp = Path(stack.enter_context(tempfile.TemporaryDirectory())) / '验收 workspace'
        temp.mkdir()
        registry = temp / 'snapshot.json'
        endpoint = ThreadingHTTPServer(('127.0.0.1', 0), Fixture)
        endpoint.reviews = []
        start(stack, endpoint)
        cfg = dict(AUTO_WIKI=True, AUTO_EXTRACT=True, MODEL_NAME='test', MODEL_KEY='fixture',
                   MODEL_URL=f'http://127.0.0.1:{endpoint.server_port}/v1/chat/completions',
                   SAG_JOURNAL='1', HERMES_PYTHON=os.getenv('HERMES_PYTHON', sys.executable))
        cli = [sys.executable, '-I', '-X', 'utf8', str(Path(__file__).with_name('sag_cli_fixture.py').resolve()),
               str(registry)]
        for attr, value in [('DATA', temp), ('AUTO', True), ('MODE', 'sag-fast'), ('cfg', cfg),
                            ('opt', cfg.get), ('_sag_command', lambda: cli)]:
            stack.enter_context(patch.object(s, attr, value))
        # The packaged browser app identifies its own service by this port.
        # Bind it ourselves before opening a page, never use an existing service.
        class QuietHandler(s.Handler):
            def log_message(self, *args):
                pass

        http = ThreadingHTTPServer(('127.0.0.1', 8765), QuietHandler)
        s.setup()
        start(stack, http)
        for target in (s.worker, s.wiki_worker):
            threading.Thread(target=target, daemon=True).start()
        pw = stack.enter_context(sync_playwright())
        browser = pw.chromium.launch(channel=os.environ.get('WS_TEST_CHROME_CHANNEL'))
        stack.callback(browser.close)
        exercise(browser.new_page(locale='zh-CN'), registry, endpoint.reviews)


if __name__ == '__main__':
    main()

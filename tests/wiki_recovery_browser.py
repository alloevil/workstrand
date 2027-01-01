"""Scripted extraction failure and recovery with a real browser and temporary SQLite."""
import os
from unittest.mock import patch
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright, expect

import server as s
from tests.test_journal_wiki_flow import JournalWikiFlow


def serve(route):
    """Dispatch only in-process test requests. No network listener is needed."""
    request = route.request
    url = urlsplit(request.url)
    if url.netloc != s.HOST:
        return route.abort()
    if url.path == '/':
        return route.fulfill(content_type='text/html; charset=utf-8', body=s.HTML.read_bytes())
    if url.path == '/state':
        with s.db() as c:
            data = s.state(c)
    elif url.path == '/editions':
        data = s.dispatch(url.path, request.post_data_json, http=True)
    else:
        return route.fulfill(status=404)
    return route.fulfill(content_type='application/json', body=s.dump(data))


def exercise(page, fixture):
    errors = []
    page.on('pageerror', lambda exc: errors.append(str(exc)))
    page.route('**/*', serve)
    fixture.save([dict(fixture.plan, title='unavailable')])
    state = fixture.drain()
    assert state['failed'] == 1
    old, = fixture.publish()
    page.goto('http://' + s.HOST)
    # Navigation must happen after the asynchronous /state bootstrap.
    # Otherwise a late initial render resets the page to project overview.
    expect(page.get_by_role('button', name='Pine', exact=True)).to_be_visible()
    page.evaluate("goDesk(8,{project:'Pine'})")
    warning = page.get_by_text('本版为草稿，部分日志未完成提取或待办复核。', exact=False)
    expect(warning).to_be_visible()
    expect(page.get_by_text('已更新', exact=True)).to_have_count(0)
    s.dispatch('/retry', dict(rev=state['rev']))
    with patch.object(s, 'extract', return_value=dict(summary='recovered')):
        assert fixture.drain()['failed'] == 0
    new, previous = fixture.publish()
    assert previous['id'] == old['id'] and not new['extraction']['partial']
    card = page.locator('.card').filter(has=page.get_by_role('heading', name='AI 专题版本')).last
    card.get_by_role('button', name='刷新', exact=True).click()
    expect(card.get_by_text('已更新', exact=True)).to_be_visible()
    expect(warning).to_have_count(0)
    card.locator('select').first.select_option('1')
    expect(warning).to_be_visible()
    assert not errors, errors
    print('Draft warning, retry and original edition history passed')


def main():
    fixture = JournalWikiFlow()
    try:
        fixture.setUp()
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel=os.environ.get('WS_TEST_CHROME_CHANNEL'))
            try:
                exercise(browser.new_page(locale='zh-CN'), fixture)
            finally:
                browser.close()
    finally:
        fixture.doCleanups()


if __name__ == '__main__':
    main()

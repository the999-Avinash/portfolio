import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
import pytest
from playwright.sync_api import sync_playwright, expect

TOKEN='browser-test-'+'x'*40

@pytest.fixture(scope='module')
def server(tmp_path_factory):
    root=tmp_path_factory.mktemp('browser')
    env={**os.environ,'NEXUS_HOSTED':'1','NEXUS_ACCESS_TOKEN':TOKEN,'NEXUS_ALLOWED_HOSTS':'127.0.0.1','NEXUS_DB':str(root/'test.db'),'NEXUS_ALLOW_REMOTE_AI':'0','NEXUS_ENABLE_ACCOUNTS':'0'}
    proc=subprocess.Popen([sys.executable,'-m','uvicorn','nexus.api:create_app','--factory','--host','127.0.0.1','--port','8765'],env=env)
    try:
        for _ in range(60):
            try:
                with urllib.request.urlopen('http://127.0.0.1:8765/health',timeout=1) as response:
                    if response.status==200: break
            except OSError: time.sleep(.25)
        else: raise RuntimeError('Test server unavailable')
        yield 'http://127.0.0.1:8765'
    finally:
        proc.terminate();proc.wait(timeout=10)

def test_workspace_browser(server,tmp_path):
    with sync_playwright() as pw:
        browser=pw.chromium.launch()
        page=browser.new_page(viewport={'width':1440,'height':900},accept_downloads=True)
        errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.on('console',lambda msg:errors.append(msg.text) if msg.type=='error' and 'Content Security Policy' in msg.text else None)
        page.goto(server)
        expect(page.get_by_role('heading',name='Projects',exact=True)).to_be_visible()
        page.screenshot(path=str(tmp_path/'projects-desktop.png'),full_page=True)
        page.get_by_role('button',name='Connect workspace').click()
        page.locator('#token').fill(TOKEN)
        page.locator('#connect').click()
        expect(page.locator('#connection-text')).to_have_text('Connected')
        page.locator('#demo').click()
        expect(page.locator('#snapshot-count')).to_have_text('1')
        page.get_by_role('button',name='Code review',exact=True).click()
        expect(page.locator('#run')).to_be_enabled()
        page.locator('#run').click()
        expect(page.locator('#approve')).to_be_enabled()
        expect(page.locator('#result')).to_contain_text('Retrieved evidence')
        page.screenshot(path=str(tmp_path/'review-desktop.png'),full_page=True)
        page.locator('#approve').click()
        expect(page.locator('#export')).to_be_enabled()
        with page.expect_download() as d: page.locator('#export').click()
        assert d.value.suggested_filename=='nexus-review.json'
        page.get_by_role('button',name='Change proposals',exact=True).click()
        page.locator('#requirement').fill('Improve authentication')
        page.locator('#criteria').fill('Missing user returns false')
        page.locator('#editpath').fill('auth.py')
        page.locator('#before').fill('return user')
        page.locator('#after').fill('return user is not None')
        page.locator('#fix').click()
        expect(page.locator('#result')).to_contain_text('Proposed patch')
        page.locator('#approve').click()
        expect(page.locator('#patch')).to_be_enabled()
        with page.expect_download() as d: page.locator('#patch').click()
        assert d.value.suggested_filename=='nexus-proposal.patch'
        page.get_by_role('button',name='Projects',exact=True).click()
        page.locator('#name').fill('Arithmetic example')
        page.locator('#files').set_input_files({'name':'math.py','mimeType':'text/plain','buffer':b'def add(a,b):\n    return a-b\n'})
        page.locator('#index').click()
        expect(page.locator('#snapshot-count')).to_have_text('2')
        page.get_by_role('button',name='Change proposals',exact=True).click()
        page.locator('#examplepath').fill('math.py')
        page.locator('#examplefunction').fill('add')
        page.locator('#examplefix').click()
        expect(page.locator('#result')).to_contain_text('Example validation')
        expect(page.locator('#result')).to_contain_text('return a + b')
        expect(page.locator('#approve')).to_be_enabled()
        page.screenshot(path=str(tmp_path/'example-repair.png'),full_page=True)
        page.set_viewport_size({'width':390,'height':844})
        page.get_by_role('button',name='Projects',exact=True).click()
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        page.screenshot(path=str(tmp_path/'projects-mobile.png'),full_page=True)
        page.get_by_role('button',name='Settings',exact=True).click()
        page.locator('#disconnect').click()
        expect(page.locator('#connection-text')).to_have_text('Not connected')
        page.get_by_role('button',name='Code review',exact=True).click()
        expect(page.locator('#run')).to_be_disabled()
        expect(page.locator('#result')).to_contain_text('No report yet')
        assert not errors,errors
        browser.close()

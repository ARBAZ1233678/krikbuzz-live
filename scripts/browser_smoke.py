#!/usr/bin/env python3
"""Optional live browser acceptance test. pip install playwright && playwright install chromium."""
import argparse, uuid, time
from playwright.sync_api import sync_playwright
p=argparse.ArgumentParser();p.add_argument('url');p.add_argument('--executable-path',default=None);args=p.parse_args()
with sync_playwright() as pw:
    browser=pw.chromium.launch(headless=True,executable_path=args.executable_path)
    ctx=browser.new_context(viewport={'width':390,'height':844});page=ctx.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto(args.url,wait_until='domcontentloaded');page.wait_for_function("document.getElementById('connection').textContent.includes('Connected')",timeout=20000)
    assert not page.evaluate('document.documentElement.scrollWidth > innerWidth')
    page.get_by_role('tab',name='Scorecard').click();assert page.locator('#scorecards table').count()>0
    page.get_by_role('tab',name='Ask AI').click();page.get_by_role('button',name='Current score').click();page.wait_for_selector('.answer small',timeout=30000)
    page.get_by_role('button',name='Sign in').click();page.get_by_role('button',name='New here? Create account').click();page.locator('#auth-name').fill('Browser Fan');page.locator('#auth-email').fill(f'fan-{uuid.uuid4().hex[:8]}@example.test');page.locator('#auth-password').fill('Browser-'+uuid.uuid4().hex);page.locator('#auth-submit').click();page.wait_for_function("document.getElementById('account').textContent.includes('Browser')")
    page.get_by_role('tab',name='Predict').click();page.wait_for_function("!document.querySelector('[data-bucket=\"6-10\"]').disabled",timeout=30000);page.locator('[data-bucket="6-10"]').click();page.locator('#predict-submit').click();page.wait_for_function("document.getElementById('predict-submit').textContent.includes('locked') || document.getElementById('predict-hint').textContent.includes('closed')",timeout=15000)
    page.get_by_role('tab',name='Fan chat').click();page.locator('#chat-text').fill('Great match!');page.get_by_role('button',name='Send').click();page.wait_for_selector('.message',timeout=30000)
    page.get_by_role('tab',name='Live',exact=True).click();page.wait_for_function("navigator.serviceWorker.controller !== null",timeout=20000);page.wait_for_timeout(500);ctx.set_offline(True);page.wait_for_function("document.getElementById('offline-banner').hidden === false",timeout=10000);page.reload(wait_until='domcontentloaded');page.wait_for_function("document.getElementById('offline-banner').hidden === false",timeout=15000);assert page.locator('#aus-score').inner_text()!='—'
    ctx.set_offline(False);page.wait_for_function("document.getElementById('connection').textContent.includes('Connected')",timeout=20000)
    assert not errors,errors
    print('Mobile browser, signup, predictions, chat, AI question and offline replay checks passed. Verify real voice and push manually.');browser.close()

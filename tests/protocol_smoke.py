"""Protocol infrastructure smoke test using simulated browser keyboard input.

This does NOT test the production app's Win32 SendInput, system clipboard, or a
remote Windows desktop. Kept separate to prevent overstating coverage.
"""
import json
from datetime import datetime,timezone
from pathlib import Path
import time
from playwright.sync_api import sync_playwright
from rfb_server import start_server

art=Path(__file__).resolve().parent/'artifacts'
art.mkdir(exist_ok=True)
results=[]
server,state=start_server()
try:
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge',headless=True)
        page=browser.new_page(viewport={'width':900,'height':650})
        errors=[]
        page.on('pageerror',lambda ex:errors.append(str(ex)))
        page.goto('http://127.0.0.1:%s/console.html'%server.server_address[1])
        page.wait_for_function('window.connected===true',timeout=15000)
        page.locator('#screen canvas').click(position={'x':100,'y':100})
        sample='TBTEST: VNC Abc 123 @#$%^&*()_+-=[]{};:\'",.<>/?\\|`~'
        page.keyboard.type(sample,delay=15)
        page.keyboard.press('Enter')
        page.keyboard.type('second line',delay=15)
        page.wait_for_timeout(300)
        expected=sample+'\nsecond line'
        actual=state.snapshot()
        results.append(dict(name='official_novnc_simulated_browser_keyboard',passed=actual['text']==expected,expected=expected,actual=actual['text'],event_count=len(actual['events']),server_errors=actual['errors'],browser_errors=errors))
        page.screenshot(path=str(art/'protocol-smoke.png'))
        (art/'protocol-smoke-events.json').write_text(json.dumps(actual,indent=2),encoding='utf-8')
        browser.close()
finally:
    server.shutdown();server.server_close()
report=dict(timestamp=datetime.now(timezone.utc).isoformat(),input_method='Playwright browser keyboard simulation; NOT production Win32 input',production_app_tested=False,real_remote_windows_tested=False,tests=results)
(art/'protocol-smoke.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps(report,ensure_ascii=True),flush=True)
raise SystemExit(0 if results and all(x['passed'] for x in results) else 1)

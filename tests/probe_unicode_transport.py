"""Observe real Unicode SendInput at an unmodified noVNC boundary.

Diagnostic uses Native/ImeScope directly and intentionally omits the production
browser packet-release compensation. It does NOT label this raw diagnostic as
a supported input path or replace the full production end-to-end tests.
"""
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import subprocess
import time
from playwright.sync_api import sync_playwright
import run_dynamic as t
import winio as w
from rfb_server import start_server

t.PREVIEW_ONLY=True
out=t.ART/'unicode-probe'
out.mkdir(exist_ok=True)
backup=t.SETTINGS.read_bytes() if t.SETTINGS.exists() else None
compiler=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
subprocess.run([str(compiler),'/nologo','/target:winexe','/codepage:65001','/r:System.Web.Extensions.dll','/out:'+str(out/'UnicodeTransportProbe.exe'),str(t.ROOT/'src/Native.cs'),str(t.ROOT/'src/ImeScope.cs'),str(t.ROOT/'tests/UnicodeTransportProbe.cs')],check=True)
server,state=start_server()
report={'real_vmware_tested':False,'production_app_chinese_tested_by_this_probe':False}
try:
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='msedge',headless=False)
        page=browser.new_page(viewport={'width':900,'height':650})
        page.goto('http://127.0.0.1:%s/console.html'%server.server_address[1])
        page.wait_for_function('window.connected===true')
        page.evaluate("document.title='TypeBridge Unicode probe noVNC';window.probeEvents=[];for(const type of ['keydown','keyup','keypress','input'])document.addEventListener(type,e=>window.probeEvents.push({type:e.type,key:e.key,code:e.code,keyCode:e.keyCode,charCode:e.charCode,data:e.data}),true)")
        hwnd=w.find_title('TypeBridge Unicode probe noVNC',prefix=True)
        app=t.App(KeyDelay=25)
        try:
            t.set_sample(app,'TBTEST: ')
            w.focus(hwnd);page.locator('#screen canvas').click(position={'x':80,'y':80});w.hotkey();report['control_status']=app.done();time.sleep(.15)
        finally:app.close()
        report['physical_control_received']=state.snapshot()['text']
        page.evaluate('window.probeEvents=[]')
        w.focus(hwnd);page.locator('#screen canvas').click(position={'x':80,'y':80})
        sender=subprocess.Popen([str(out/'UnicodeTransportProbe.exe'),str(hwnd),str(out/'native-send.json')])
        sender.wait(timeout=10);time.sleep(.3)
        report['native_sender']=json.loads((out/'native-send.json').read_text(encoding='utf-8-sig'))
        report['requested_chinese']='签退二维码，中文输入！'
        report['received_after_unicode']=state.snapshot()['text']
        report['chinese_arrived']=report['received_after_unicode']=='TBTEST: 签退二维码，中文输入！'
        report['dom_events']=page.evaluate('window.probeEvents')
        report['rfb_events']=state.snapshot()['events']
        report['server_errors']=state.snapshot()['errors']
        browser.close()
except Exception as ex:
    import traceback
    report['error']=repr(ex);traceback.print_exc()
finally:
    server.shutdown();server.server_close()
    if backup is None:t.SETTINGS.unlink(missing_ok=True)
    else:t.SETTINGS.write_bytes(backup)
    report['timestamp']=datetime.now(timezone.utc).isoformat()
    (t.ART/'unicode-transport-probe.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=True),flush=True)

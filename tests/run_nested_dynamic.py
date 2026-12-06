"""Product SendInput → real outer noVNC → simulated remote keyboard →
real independent inner noVNC → independent RFB receiver.

The intermediate Windows/hypervisor is SIMULATED with CDP keyboard events.
No claim of actual VMware/Hyper-V/VirtualBox guest testing is made.
"""
from datetime import datetime, timezone
import json
import hashlib
from pathlib import Path
import queue
import time

from playwright.sync_api import sync_playwright
import run_dynamic as t
import winio as w
from nested_key_relay import NestedKeyRelay
from rfb_server import start_server


def held_keysyms(events):
    held = set()
    for event in events:
        if event['down']:
            held.add(event['keysym'])
        else:
            held.discard(event['keysym'])
    return sorted(held)


def terminal(status):
    return status.startswith(('已停止：', '已取消', '未开始输入：')) or '请核对目标文字' in status


def main():
    t.PREVIEW_ONLY = True
    artifact = t.ART / 'nested'
    artifact.mkdir(exist_ok=True)
    original = t.SETTINGS.read_bytes() if t.SETTINGS.exists() else None
    pending = queue.Queue()
    outer_server, outer_state = start_server(key_sink=lambda down, keysym: pending.put((down, keysym)))
    inner_server, inner_state = start_server()
    results, page_errors = [], []
    error = None
    environment = w.desktop_status()
    try:
        if not environment['input_desktop_accessible'] or not environment['foreground_window_available']:
            raise RuntimeError('Interactive input desktop unavailable: '+json.dumps(environment))
        with sync_playwright() as p:
            outer_browser = p.chromium.launch(channel='msedge', headless=False,
                args=['--window-size=1000,760','--window-position=40,40','--no-first-run'])
            inner_browser = p.chromium.launch(channel='msedge', headless=True)
            outer = outer_browser.new_page(viewport={'width':900,'height':650})
            inner = inner_browser.new_page(viewport={'width':900,'height':650})
            for page, server in [(outer,outer_server),(inner,inner_server)]:
                page.on('pageerror', lambda ex: page_errors.append(str(ex)))
                page.goto('http://127.0.0.1:%s/console.html'%server.server_address[1])
                page.wait_for_function('window.connected===true', timeout=15000)
            outer.evaluate("document.title='TypeBridge nested outer noVNC'")
            inner.evaluate("document.title='Simulated innermost VM console - noVNC'")
            # Playwright normally emulates focused pages even when the native
            # window is inactive. Honor actual OS focus here so noVNC's real
            # window-blur key-release handler runs, as it does for users.
            outer_cdp=outer.context.new_cdp_session(outer)
            outer_cdp.send('Emulation.setFocusEmulationEnabled',{'enabled':False})
            inner.locator('#screen canvas').click(position={'x':100,'y':100})
            outer_window = w.find_title('TypeBridge nested outer noVNC', prefix=True)
            cdp = inner.context.new_cdp_session(inner)

            def run_case(name, sample, action=None, drop=None):
                outer_state.reset(); inner_state.reset()
                if not pending.empty():
                    raise RuntimeError('Undrained events before next test')
                relay = NestedKeyRelay(cdp,drop_keysym=drop)
                app = t.App(KeyDelay=0,StartDelay=0,TabsAsSpaces=False)
                triggered = False
                try:
                    t.set_sample(app,sample)
                    w.focus(outer_window)
                    outer.locator('#screen canvas').click(position={'x':100,'y':100})
                    time.sleep(.2)
                    w.hotkey()
                    deadline = time.monotonic()+25
                    last_event = time.monotonic()
                    while time.monotonic()<deadline:
                        try:
                            down, keysym = pending.get_nowait()
                        except queue.Empty:
                            time.sleep(.003)
                        else:
                            relay.forward(down, keysym)
                            last_event = time.monotonic()
                        if action and not triggered and len(inner_state.snapshot()['text'])>=14:
                            if action=='cancel': w.press(27)
                            elif action=='focus': w.focus(app.hwnd)
                            triggered=True
                        status = app.status()
                        if (terminal(status) and pending.empty() and time.monotonic()-last_event>.8
                                and not held_keysyms(outer_state.snapshot()['events'])
                                and not held_keysyms(inner_state.snapshot()['events'])):
                            break
                    else:
                        (artifact/(name+'-timeout-events.json')).write_text(json.dumps(dict(outer=outer_state.snapshot(),relay=relay.events,inner=inner_state.snapshot(),foreground_class=w.class_name(w.u.GetForegroundWindow()) if w.u.GetForegroundWindow() else None),indent=2),encoding='utf-8')
                        raise TimeoutError('Nested forwarding did not settle: '+app.status())
                    actual = inner_state.snapshot()
                    outer_actual = outer_state.snapshot()
                    record = dict(name=name,expected=sample,actual=actual['text'],status=app.status(),
                        outer_event_count=len(outer_actual['events']),inner_event_count=len(actual['events']),
                        outer_text=outer_actual['text'],relay_event_count=len(relay.events),
                        relay_held_codes=sorted(relay.held_codes),final_held_keysyms=held_keysyms(actual['events']),
                        outer_dom_focus_at_end=outer.evaluate('document.hasFocus()'),
                        first_hop='production Win32 SendInput into visible official noVNC',
                        intermediate_hop='SIMULATED remote Windows keyboard using CDP Input.dispatchKeyEvent',
                        final_hop='independent official noVNC and RFB server; NOT a real VM')
                    healthy = not page_errors and not outer_actual['errors'] and not actual['errors']
                    released = not record['relay_held_codes'] and not record['final_held_keysyms']
                    if drop is not None:
                        record['injected_fault']='drop one Z key-down in the intermediate hop'
                        record['passed']=healthy and released and relay.dropped and actual['text']!=sample and outer_actual['text']==sample
                        record['meaning']='validator detected corruption; this is not successful input'
                    elif action:
                        reason='已取消' if action=='cancel' else '目标窗口已改变'
                        record['passed']=healthy and released and triggered and bool(actual['text']) and sample.startswith(actual['text']) and len(actual['text'])<len(sample) and reason in app.status()
                        record['meaning']='source stopped; already-transmitted events were allowed to drain'
                    else:
                        record['passed']=healthy and released and actual['text']==sample and outer_actual['text']==sample and '请核对目标文字' in app.status()
                    results.append(record)
                    print(('PASS ' if record['passed'] else 'FAIL ')+name,flush=True)
                    if not record['passed']: print(json.dumps(record,ensure_ascii=True),flush=True)
                    (artifact/(name+'-events.json')).write_text(json.dumps(dict(outer=outer_actual,relay=relay.events,inner=actual),indent=2),encoding='utf-8')
                    if name=='nested_ascii_punctuation_multiline_tab':
                        inner.wait_for_timeout(200)
                        inner.screenshot(path=str(artifact/'innermost-receiver.png'))
                    return record
                finally:
                    app.close()

            sample='TBTEST: Nested VM Abc 019 @#$%^&*()_+-=[]{};:\'",.<>/?\\|`~\nSecond\tline'
            run_case('nested_ascii_punctuation_multiline_tab',sample)
            run_case('nested_escape_stops_source','TBTEST: '+('Abc123_'*20),action='cancel')
            run_case('nested_focus_change_stops_source','TBTEST: '+('Abc123_'*20),action='focus')
            run_case('nested_chinese_unicode_capable_boundary','TBTEST: 签退二维码，中文输入！')
            run_case('nested_corruption_is_detected','TBTEST: before Z after',drop=ord('Z'))
            inner_browser.close(); outer_browser.close()
    except Exception as ex:
        import traceback
        error=repr(ex); traceback.print_exc()
    finally:
        outer_server.shutdown();outer_server.server_close()
        inner_server.shutdown();inner_server.server_close()
        if original is None:t.SETTINGS.unlink(missing_ok=True)
        else:t.SETTINGS.write_bytes(original)
        report=dict(binary_sha256=hashlib.sha256((t.ROOT/'dist/TypeBridge.exe').read_bytes()).hexdigest(),timestamp=datetime.now(timezone.utc).isoformat(),scope='real production source and two independent noVNC/RFB hops; intermediate Windows/VM keyboard is simulated',
            source='actual production preview UI',system_clipboard_tested=False,real_remote_windows_tested=False,real_nested_hypervisor_tested=False,
            environment=environment,tests=results,page_errors=page_errors,error=error,status='finished' if not error else 'incomplete')
        (t.ART/'nested-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if not error and len(results)==5 and all(x['passed'] for x in results) else 1


if __name__=='__main__':
    raise SystemExit(main())

"""Drive production UI + SendInput, compare independent received contents.

Requires an unlocked interactive Windows desktop. Tests temporarily use focus
and clipboard. Test receiver restores the clipboard formats it could snapshot.
"""
import argparse
import ctypes
import hashlib
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import winio as w

ROOT = Path(__file__).resolve().parent.parent
ART = ROOT / 'tests' / 'artifacts'
SETTINGS = ROOT / 'dist' / 'settings.json'
RESULTS = []
PREVIEW_ONLY = False


def poll(fn, timeout=8):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        result = fn()
        if result:
            return result
        time.sleep(.025)
    raise TimeoutError('Condition not met')


def record(name, expected, actual, ok=None, **detail):
    passed = expected == actual if ok is None else ok
    item = dict(name=name, passed=bool(passed), expected=expected, actual=actual, **detail)
    RESULTS.append(item)
    print(('PASS ' if passed else 'FAIL ') + name, flush=True)
    if not passed:
        print(json.dumps(item, ensure_ascii=True), flush=True)
    return item


class App:
    def __init__(self, **settings):
        p = dict(Source=1 if PREVIEW_ONLY else 0, Hotkey=0, KeyDelay=25, StartDelay=0, LineDelay=0, NewlinesAsSpaces=False, TabsAsSpaces=True, AppendEnter=False)
        p.update(settings)
        SETTINGS.write_text(json.dumps(p), encoding='utf-8')
        self.process = subprocess.Popen([str(ROOT / 'dist' / 'TypeBridge.exe')], cwd=ROOT)
        self.hwnd = w.find_title('TypeBridge · 剪贴板模拟输入')
        owner=w.W.DWORD()
        w.u.GetWindowThreadProcessId(self.hwnd,ctypes.byref(owner))
        if owner.value!=self.process.pid:
            self.process.terminate();self.process.wait(timeout=5)
            raise RuntimeError('Found another TypeBridge instance; refusing to drive an unowned window')
        try:
            poll(lambda: any('快捷键已注册' in w.text(h) or '注册快捷键失败' in w.text(h) or '无法安装 Esc' in w.text(h) for h in w.windows(self.hwnd)))
            self.status_hwnd = next(h for h in w.windows(self.hwnd) if '快捷键已注册' in w.text(h) or '注册快捷键失败' in w.text(h) or '无法安装 Esc' in w.text(h))
            if '快捷键已注册' not in self.status():
                raise RuntimeError('Production app unavailable: '+self.status())
        except BaseException:
            self.process.terminate(); self.process.wait(timeout=5)
            raise

    def status(self):
        return w.text(self.status_hwnd)

    def done(self, timeout=12):
        start_button=w.child(self.hwnd,'倒计时后输入')
        return poll(lambda: (s if w.u.IsWindowEnabled(start_button) and (s.startswith(('已停止：', '已取消', '未开始输入：', '剪贴板中没有')) or ('请核对目标文字' in s)) else None) if (s := self.status()) else None, timeout)

    def button(self, label):
        h = w.child(self.hwnd, label)
        w.u.SendMessageW(h, 0xf5, 0, 0)  # BM_CLICK invokes the production button handler.

    def screenshot(self, name):
        w.focus(self.hwnd)
        time.sleep(.2)
        w.capture_window(self.hwnd,ART/name)

    def close(self):
        if self.process.poll() is None:
            w.terminate_app(self.hwnd, self.process)
        time.sleep(.12)


def read_received():
    try:
        return (ART / 'received.txt').read_text(encoding='utf-8').replace('\r\n', '\n')
    except (OSError, UnicodeDecodeError):
        return None


def clear_receiver(edit):
    receiver=w.find_title('TypeBridge Test Receiver')
    w.u.SendMessageW(w.child(receiver,'Clear test receiver'),0xf5,0,0)
    poll(lambda: read_received() == '')


def receiver_focus(hwnd, edit):
    w.focus(hwnd)
    edit=next(h for h in w.windows(hwnd) if '.EDIT.' in w.class_name(h))
    w.click(edit)
    time.sleep(.2)


def set_sample(app, value):
    if not PREVIEW_ONLY:
        w.set_clipboard(value)
        return
    edits=[h for h in w.windows(app.hwnd) if '.EDIT.' in w.class_name(h) and w.rect(h)[3]-w.rect(h)[1]>70]
    if len(edits)!=1:
        raise RuntimeError('Cannot identify actual preview control')
    w.set_text(edits[0],value)


def local_tests(receiver, edit):
    sample = 'TBTEST: Hello VNC 123! @#$%^&*()_+-=[]{};:\'",.<>/?\\|`~'
    app = App()
    try:
        clear_receiver(edit); set_sample(app,sample); receiver_focus(receiver, edit); w.hotkey()
        status = app.done()
        record('windows_auto_ascii_punctuation', sample, read_received(), status=status, evidence='Independent Windows TextBox TextChanged file')
        app.screenshot('app.png')
    finally:
        app.close()

    sample = 'TBTEST: 中文输入，全角标点。 café Ω 😀\n第二行\tend'
    app = App(KeyDelay=15)
    try:
        clear_receiver(edit); set_sample(app,sample); receiver_focus(receiver, edit); w.hotkey(); status = app.done()
        record('windows_unicode_chinese_emoji_multiline', sample.replace('\t', '    '), read_received(), status=status)
        w.focus(receiver); time.sleep(.2); w.capture_window(receiver,ART/'windows-receiver.png')
    finally:
        app.close()

    app = App()
    try:
        clear_receiver(edit); set_sample(app,'TBTEST: ASCII then 中文'); receiver_focus(receiver, edit); w.hotkey(); status = app.done()
        record('auto_mixed_ascii_chinese_without_mode_choice', 'TBTEST: ASCII then 中文', read_received(), status=status)
    finally:
        app.close()

    app = App(NewlinesAsSpaces=True, AppendEnter=True)
    try:
        clear_receiver(edit); set_sample(app,'TBTEST: A\r\nB\rC\tD'); receiver_focus(receiver, edit); w.hotkey(); status=app.done()
        record('newline_space_tab_expansion_append_enter', 'TBTEST: A B C    D\n', read_received(), status=status)
    finally:
        app.close()

    app = App(TabsAsSpaces=False)
    try:
        clear_receiver(edit); set_sample(app,'TBTEST: A\tB\nC'); receiver_focus(receiver, edit); w.hotkey(); status=app.done()
        record('literal_tab_and_enter_keys', 'TBTEST: A\tB\nC', read_received(), status=status)
    finally:
        app.close()

    if not PREVIEW_ONLY:
        app = App(StartDelay=1)
        try:
            clear_receiver(edit); w.set_clipboard('TBTEST: snapshot-A'); receiver_focus(receiver, edit); start=time.monotonic(); w.hotkey()
            poll(lambda: '将在' in app.status()); w.set_clipboard('TBTEST: snapshot-B')
            time.sleep(.25); before=read_received(); status=app.done(); elapsed=time.monotonic()-start
            record('countdown_and_clipboard_snapshot', 'TBTEST: snapshot-A', read_received(), ok=read_received()=='TBTEST: snapshot-A' and before=='' and elapsed>=1, no_input_during_countdown=before=='', elapsed_seconds=elapsed, status=status)
        finally:
            app.close()

    app = App(StartDelay=3)
    try:
        clear_receiver(edit); set_sample(app,'TBTEST: should-never-type'); receiver_focus(receiver, edit); w.hotkey()
        poll(lambda:'将在' in app.status()); start=time.monotonic(); w.press(27); status=app.done(); time.sleep(.25)
        record('escape_cancels_countdown', '', read_received(), ok=read_received()=='' and '已取消' in status, cancel_latency_ms=(time.monotonic()-start)*1000, status=status)
    finally:
        app.close()

    app = App(KeyDelay=60)
    try:
        sample='TBTEST: '+('abcdefghij'*12)
        clear_receiver(edit); set_sample(app,sample); receiver_focus(receiver, edit); w.hotkey()
        poll(lambda:len(read_received() or '')>=12); start=time.monotonic(); w.press(27); status=app.done(); after=read_received(); time.sleep(.3)
        record('escape_stops_active_typing', 'nonempty proper prefix; no later characters', after, ok=bool(after) and sample.startswith(after) and len(after)<len(sample) and read_received()==after and '已取消' in status, cancel_latency_ms=(time.monotonic()-start)*1000, status=status)
    finally:
        app.close()

    app = App(KeyDelay=50)
    try:
        sample='TBTEST: '+('0123456789'*10)
        clear_receiver(edit); set_sample(app,sample); receiver_focus(receiver, edit); w.hotkey()
        poll(lambda:len(read_received() or '')>=12); w.focus(app.hwnd); status=app.done(); after=read_received(); time.sleep(.2)
        record('focus_change_stops_typing', 'proper prefix and explicit focus error', after, ok=bool(after) and sample.startswith(after) and len(after)<len(sample) and read_received()==after and '目标窗口已改变' in status, status=status)
    finally:
        app.close()

    app=App(LineDelay=1800)
    try:
        clear_receiver(edit); set_sample(app,'TBTEST: first\nsecond'); receiver_focus(receiver,edit); w.hotkey()
        poll(lambda:(read_received() or '').endswith('\n')); time.sleep(.2); during=read_received(); w.press(27); status=app.done()
        record('line_delay_and_escape', 'TBTEST: first\n', read_received(), ok=read_received()=='TBTEST: first\n' and during=='TBTEST: first\n' and '已取消' in status, status=status)
    finally:
        app.close()

    app=App()
    try:
        clear_receiver(edit); sample='TBTEST: click-target'; set_sample(app,sample); w.focus(app.hwnd); app.button('点击目标后输入')
        poll(lambda:'请点击目标输入框' in app.status()); receiver_focus(receiver,edit); status=app.done()
        record('actual_mouse_selects_target', sample, read_received(), status=status)
    finally:
        app.close()

    app=App(Source=1)
    try:
        clear_receiver(edit)
        if not PREVIEW_ONLY: w.set_clipboard('TBTEST: clipboard-value')
        edits=[h for h in w.windows(app.hwnd) if '.EDIT.' in w.class_name(h) and w.rect(h)[3]-w.rect(h)[1]>70]
        if len(edits)!=1: raise RuntimeError('Cannot identify real preview control')
        w.set_text(edits[0], 'TBTEST: edited-preview 中文'); receiver_focus(receiver,edit); w.hotkey(); status=app.done()
        record('editable_preview_source', 'TBTEST: edited-preview 中文', read_received(), status=status)
    finally:
        app.close()

    app=App(KeyDelay=30)
    try:
        clear_receiver(edit); sample='TBTEST: 1234567890'; set_sample(app,sample); receiver_focus(receiver,edit)
        start=time.monotonic(); w.hotkey(); status=app.done(); elapsed=time.monotonic()-start
        record('configured_typing_speed', sample, read_received(), ok=read_received()==sample and elapsed>=len(sample)*.025, elapsed_seconds=elapsed, minimum_expected_seconds=len(sample)*.025, status=status)
    finally:
        app.close()


def novnc_tests():
    from playwright.sync_api import sync_playwright
    from rfb_server import start_server
    server,state=start_server()
    browser=None
    try:
        with sync_playwright() as p:
            # A visible real browser is required: Win32 SendInput cannot type
            # into a headless browser. Browser keyboard APIs are NOT used.
            browser=p.chromium.launch(channel='msedge',headless=False,args=['--window-size=1000,760','--window-position=40,40','--no-first-run'])
            page=browser.new_page(viewport={'width':900,'height':650})
            errors=[]
            page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto('http://127.0.0.1:%s/console.html'%server.server_address[1])
            page.wait_for_function('window.connected===true',timeout=15000)
            hwnd=w.find_title('TypeBridge noVNC protocol test',prefix=True)

            def focus_console():
                w.focus(hwnd)
                # This only places focus; it never injects the sample text.
                page.locator('#screen canvas').click(position={'x':100,'y':100})
                time.sleep(.08)

            sample='TBTEST: VNC Abc 123 @#$%^&*()_+-=[]{};:\'",.<>/?\\|`~\nsecond line'
            app=App(KeyDelay=30)
            try:
                state.reset(); set_sample(app,sample); focus_console(); w.hotkey(); status=app.done(15); time.sleep(.3)
                received=state.snapshot()
                record('novnc_physical_ascii_punctuation_multiline',sample,received['text'],status=status,rfb_keyevent_count=len(received['events']),server_errors=received['errors'],browser_errors=errors,layer='Win32 SendInput → real Edge → official noVNC → WebSocket → RFB KeyEvent test receiver')
                (ART/'rfb-events.json').write_text(json.dumps(received,indent=2),encoding='utf-8')
                page.screenshot(path=str(ART/'novnc-receiver.png'))
            finally:
                app.close()

            app=App(KeyDelay=50)
            try:
                state.reset(); sample='TBTEST: '+('abcdefghij'*12); set_sample(app,sample); focus_console(); w.hotkey()
                poll(lambda:len(state.snapshot()['text'])>=12); w.press(27); status=app.done(); time.sleep(.2); after=state.snapshot()['text']; time.sleep(.3)
                record('novnc_escape_stops_forwarding','nonempty proper prefix; no later events',after,ok=bool(after) and sample.startswith(after) and len(after)<len(sample) and state.snapshot()['text']==after and '已取消' in status,status=status)
            finally:
                app.close()

            # Common Chinese must traverse the actual Unicode input route.
            app=App(KeyDelay=30)
            try:
                page.evaluate("window.unicodeProbe=[]; for(const type of ['keydown','keyup'])document.addEventListener(type,e=>window.unicodeProbe.push({type:e.type,key:e.key,code:e.code,keyCode:e.keyCode}),true)")
                state.reset(); sample='TBTEST: 签退二维码，中文输入！'; set_sample(app,sample); focus_console(); w.hotkey(); status=app.done(); time.sleep(.3)
                actual=state.snapshot()['text']
                record('novnc_chinese_unicode_auto_input',sample,actual,status=status,classification='common BMP Chinese input route; actual VMware is not tested',layer='production SendInput through official noVNC to simulated RFB endpoint',dom_events=page.evaluate('window.unicodeProbe'))
            finally:
                app.close()
            browser.close(); browser=None
    finally:
        server.shutdown(); server.server_close()


def main():
    global PREVIEW_ONLY
    parser=argparse.ArgumentParser()
    parser.add_argument('--local-only',action='store_true')
    parser.add_argument('--preview-only',action='store_true',help='Test real input from the preview source; system clipboard remains untested')
    parser.add_argument('--novnc-only',action='store_true',help='Run the real browser/VNC chain without local receiver cases')
    args=parser.parse_args()
    PREVIEW_ONLY=args.preview_only
    ART.mkdir(exist_ok=True)
    original_settings=SETTINGS.read_bytes() if SETTINGS.exists() else None
    receiver=None
    error=None
    environment=w.desktop_status()
    try:
        needed=['input_desktop_accessible','foreground_window_available']
        if not PREVIEW_ONLY: needed.append('clipboard_accessible')
        if not all(environment[k] for k in needed):
            raise RuntimeError('Interactive desktop or clipboard is inaccessible. Unlock Windows and run from an interactive desktop. Details: '+json.dumps(environment))
        if args.novnc_only:
            novnc_tests()
            return 1 if any(not x['passed'] for x in RESULTS) else 0
        compiler=Path(os.environ['WINDIR'])/'Microsoft.NET'/'Framework64'/'v4.0.30319'/'csc.exe'
        subprocess.run([str(compiler),'/nologo','/target:winexe','/codepage:65001','/r:System.Windows.Forms.dll','/r:System.Drawing.dll','/out:'+str(ART/'Receiver.exe'),str(ROOT/'tests'/'Receiver.cs')],check=True)
        handle_path=ART/'received.txt.handles'
        if handle_path.exists(): handle_path.unlink()
        receiver=subprocess.Popen([str(ART/'Receiver.exe'),str(ART/'received.txt')],cwd=ROOT)
        poll(lambda:handle_path.exists())
        hwnd,edit=map(int,handle_path.read_text().split(','))
        local_tests(hwnd,edit)
        if not args.local_only:
            novnc_tests()
    except Exception as ex:
        import traceback
        error=repr(ex)
        traceback.print_exc()
    finally:
        if receiver and receiver.poll() is None:
            w.u.PostMessageW(hwnd,0x10,0,0)
            try: receiver.wait(timeout=5)
            except subprocess.TimeoutExpired: receiver.terminate()
        if original_settings is None:
            SETTINGS.unlink(missing_ok=True)
        else:
            SETTINGS.write_bytes(original_settings)
        report=dict(binary_sha256=hashlib.sha256((ROOT/'dist/TypeBridge.exe').read_bytes()).hexdigest(),timestamp=datetime.now(timezone.utc).isoformat(),scope='actual Windows receiver + official noVNC / simulated RFB endpoint',source='preview' if PREVIEW_ONLY else 'system clipboard',system_clipboard_tested=not PREVIEW_ONLY and bool(RESULTS),real_remote_windows_tested=False,environment=environment,status='blocked' if error and not RESULTS else 'finished',noVNC_commit='6f686ebc7c14b6009119d492778a7193d5f19c3d',tests=RESULTS,error=error)
        report_path=ART/('novnc-report.json' if args.novnc_only else 'preview-report.json' if PREVIEW_ONLY else 'report.json')
        report_path.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        print('REPORT '+str(report_path),flush=True)
    return 1 if error or any(not x['passed'] for x in RESULTS) else 0


if __name__=='__main__':
    sys.exit(main())

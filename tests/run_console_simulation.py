"""Real Win32 input to simulated client windows, NOT actual hypervisors.

Each Receiver binary uses a known client process name to exercise production
auto-detection. It is visibly titled TypeBridge Test Receiver. Actual text is
read from its TextChanged log; no expected text is written to the receiver.
"""
from datetime import datetime,timezone
import ctypes as C
import json
import os
from pathlib import Path
import subprocess
import time
import run_dynamic as t
import winio as w

t.PREVIEW_ONLY=True
sample='TBTEST: VM Abc 123 @#$%^&*()_+-=[]{};:\'",.<>/?\\|`~\nsecond line'
profiles={'vmware':'VMware','VirtualBoxVM':'VirtualBox','vmconnect':'Hyper-V','vncviewer':'VNC'}
art=t.ART/'console-simulation'
art.mkdir(exist_ok=True)
backup=t.SETTINGS.read_bytes() if t.SETTINGS.exists() else None
results=[]
compiler=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
imm=C.WinDLL('imm32')
imm.ImmGetDefaultIMEWnd.argtypes=[w.W.HWND];imm.ImmGetDefaultIMEWnd.restype=w.W.HWND


def ime_open(edit):
    window=imm.ImmGetDefaultIMEWnd(edit)
    return bool(w.u.SendMessageW(window,0x283,5,0)) if window else None


try:
    for process_name,label in profiles.items():
        target=art/(process_name+'.exe')
        subprocess.run([str(compiler),'/nologo','/target:winexe','/codepage:65001','/r:System.Windows.Forms.dll','/r:System.Drawing.dll','/out:'+str(target),str(t.ROOT/'tests/Receiver.cs')],check=True)
        path=art/(process_name+'-received.txt')
        handles=Path(str(path)+'.handles');handles.unlink(missing_ok=True)
        receiver=subprocess.Popen([str(target),str(path)])
        app=None;hwnd=None
        try:
            t.poll(lambda:handles.exists());hwnd,edit=map(int,handles.read_text().split(','))
            app=t.App(KeyDelay=10)
            t.set_sample(app,sample)
            t.receiver_focus(hwnd,edit)
            before=ime_open(edit)
            w.hotkey();status=app.done(20);time.sleep(.1)
            actual=path.read_text(encoding='utf-8')
            after=ime_open(edit)
            hints=[w.text(h) for h in w.windows(app.hwnd) if w.text(h).startswith('已识别：')]
            detected=any(label in hint for hint in hints)
            held=[key for key in (0x10,0x11,0x12) if w.u.GetAsyncKeyState(key)&0x8000]
            item=dict(name=label,simulated_process_name=process_name,passed=actual==sample and detected and before==after and not held,expected=sample,actual=actual,detected=detected,ime_before=before,ime_after=after,modifiers_still_held=held,status=status,real_client_tested=False)
            if process_name=='vmware':
                item.update(name='fake_VMware_without_real_host_interface_refusal',expected='',passed=actual=='' and '本机 Workstation 键盘接口' in status,meaning='A renamed receiver is not a real Workstation installation; rejection only')
            results.append(item)
            description='VMware connection-required refusal (simulated)' if process_name=='vmware' else label+' simulated console receiver'
            print(('PASS ' if item['passed'] else 'FAIL ')+description,flush=True)
            if not item['passed']:print(json.dumps(item,ensure_ascii=True),flush=True)
        finally:
            if app:app.close()
            if receiver.poll() is None:
                w.u.PostMessageW(hwnd,0x10,0,0)
                try:receiver.wait(timeout=3)
                except subprocess.TimeoutExpired:receiver.terminate()
finally:
    if backup is None:t.SETTINGS.unlink(missing_ok=True)
    else:t.SETTINGS.write_bytes(backup)
    report=dict(timestamp=datetime.now(timezone.utc).isoformat(),scope='production SendInput to independent Windows receivers with simulated client fingerprints; NOT actual VMware/VirtualBox/Hyper-V/VNC clients',actual_virtual_machines_tested=False,tests=results)
    (t.ART/'console-simulation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
raise SystemExit(0 if len(results)==len(profiles) and all(x['passed'] for x in results) else 1)

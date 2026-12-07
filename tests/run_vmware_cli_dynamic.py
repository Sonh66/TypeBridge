"""Unconfigured production UI -> installed vmcli -> real guest serial.

Requires the isolated BIOS VM only. No VNC, input driver, guest tools or
connection dialog. Includes literal Windows command-line metacharacters.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import time
import run_dynamic as t
import winio as w

t.PREVIEW_ONLY=True
folder=t.ART/'real-vmware'
config=json.loads((folder/'connection.json').read_text())
vmx=str(Path(config['vmx']).resolve())
if Path(vmx)!=(folder/'keyboard-test.vmx').resolve():raise RuntimeError('Unexpected VM path')
backup=t.SETTINGS.read_bytes() if t.SETTINGS.exists() else None
results=[]
app=None
top=w.find_title('TypeBridge isolated keyboard test - VMware Workstation')
title=w.text(top)


def serial():return (folder/'guest-input.log').read_bytes()
def delta(before):return serial()[len(before):].decode('ascii','replace')
def start(sample):
    t.set_sample(app,sample);before=serial()
    # Activate the known test target first, then invoke the real background
    # start button with zero countdown. No injected mouse hook is required.
    w.focus(top);app.button('倒计时后输入')
    return before
def record(name,expected,actual,ok=None,**detail):
    detail['routing_hint']=[w.text(h) for h in w.windows(app.hwnd) if any(s in w.text(h) for s in ['免驱键盘接口','已识别：'])]
    item=dict(name=name,expected=expected,actual=actual,passed=expected==actual if ok is None else bool(ok),**detail)
    results.append(item);print(('PASS ' if item['passed'] else 'FAIL ')+name,flush=True)
    if not item['passed']:print(json.dumps(item,ensure_ascii=True),flush=True)


try:
    app=t.App(StartDelay=0,KeyDelay=25)
    print('Owned app PID '+str(app.process.pid),flush=True)
    print('Source selectors '+repr([(w.text(h),w.u.SendMessageW(h,0x147,0,0)) for h in w.windows(app.hwnd) if 'COMBOBOX' in w.class_name(h)]),flush=True)
    for name,sample,expected in [
        ('auto_vmware_cli_ascii_case_punctuation','Abc 019 !@#$%^&*()_+-=[]{};:\'",.<>/?\\|`~',None),
        ('auto_vmware_cli_multiline_tab','A\r\nB\tC','A\rB    C'),
        ('cli_metacharacters_are_literal','& calc.exe | powershell %PATH% $HOME',None),
    ]:
        before=start(sample);status=app.done(60);time.sleep(.2)
        record(name,sample if expected is None else expected,delta(before),status=status)
    before=start('prefix 中文');status=app.done();time.sleep(.2)
    record('chinese_rejected_before_any_character','',delta(before),ok=delta(before)=='' and '整段未发送' in status,status=status)
    sample='ABCDEFGHIJ'*10
    before=start(sample);t.poll(lambda:len(delta(before))>=6,20);app.button('停止（Esc）');status=app.done();time.sleep(.3);actual=delta(before);time.sleep(.3)
    record('cli_stop_button_stops_source','proper prefix',actual,ok=bool(actual) and sample.startswith(actual) and len(actual)<len(sample) and delta(before)==actual and '已取消' in status,status=status)
    before=start('aftercancel123');status=app.done(30);time.sleep(.2)
    record('cli_no_shift_stuck_after_cancel','aftercancel123',delta(before),status=status)
    w.set_text(top,'Different VM - VMware Workstation');before=start('wrongtarget');status=app.done();time.sleep(.2)
    record('cli_wrong_vm_name_prevents_input','',delta(before),ok=delta(before)=='' and '匹配' in status,status=status)
    w.set_text(top,title)
    before=start(sample);t.poll(lambda:len(delta(before))>=6,20);w.set_text(top,'Different VM - VMware Workstation');status=app.done();time.sleep(.3);actual=delta(before);time.sleep(.3)
    record('cli_active_vm_title_change_stops_source','proper prefix',actual,ok=bool(actual) and sample.startswith(actual) and len(actual)<len(sample) and delta(before)==actual and '虚拟机已改变' in status,status=status)
    w.set_text(top,title)
    before=start(sample);t.poll(lambda:len(delta(before))>=6,20)
    subprocess.run([r'D:\VMware\vmrun.exe','-T','ws','stop',vmx,'hard'],check=True,timeout=15)
    status=app.done(20);time.sleep(.2);actual=delta(before)
    record('cli_vm_poweroff_reports_failure','proper prefix and explicit failure',actual,ok=bool(actual) and sample.startswith(actual) and len(actual)<len(sample) and status.startswith('已停止：'),status=status)
except Exception as ex:
    import traceback
    results.append(dict(name='harness_error',passed=False,error=repr(ex)));traceback.print_exc()
finally:
    w.set_text(top,title)
    if app:app.close()
    if backup is None:t.SETTINGS.unlink(missing_ok=True)
    else:t.SETTINGS.write_bytes(backup)
    report=dict(binary_sha256=hashlib.sha256((t.ROOT/'dist/TypeBridge.exe').read_bytes()).hexdigest(),
        real_vmware=True,vmware_version='17.6.4 build-24832109',guest='independent BIOS receiver; not Windows',
        backend='production automatic vmcli MKS sendKeySequence',vnc_used=False,installed_driver=False,
        guest_tools=False,windows_guest_verified=False,chinese_verified=False,tests=results)
    (folder/'cli-production-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
if len(results)!=9 or not all(x['passed'] for x in results):raise SystemExit(1)

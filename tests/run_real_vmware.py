"""Production UI -> real VMware built-in VNC -> independent BIOS serial log.

Requires only the isolated diskless VM prepared by prepare_real_vmware.py.
This is a real hypervisor test, but not a Windows guest or nested VNC test.
Credentials remain in ignored local artifacts and never enter this report.
"""
import json
import hashlib
import time
import winio as w
import run_dynamic as t

t.PREVIEW_ONLY=True
folder=t.ART/'real-vmware'
config=json.loads((folder/'connection.json').read_text())
backup=t.SETTINGS.read_bytes() if t.SETTINGS.exists() else None
results=[]
app=None
top=next(h for h in w.windows() if w.text(h).startswith('TypeBridge isolated keyboard test - VMware'))
title=w.text(top)
console=max((h for h in w.windows(top) if 'mks' in w.class_name(h).lower()),key=lambda h:(w.rect(h)[2]-w.rect(h)[0])*(w.rect(h)[3]-w.rect(h)[1]))


def received():return (folder/'guest-input.log').read_bytes()


def record(name,expected,actual,ok=None,**details):
    passed=expected==actual if ok is None else bool(ok)
    results.append(dict(name=name,expected=expected,actual=actual,passed=passed,**details))
    print(('PASS ' if passed else 'FAIL ')+name,flush=True)
    if not passed:print(json.dumps(results[-1],ensure_ascii=True),flush=True)


def setup(password=None,should_connect=True):
    # Release VMware's host mouse/keyboard capture before operating the local
    # dialog. The direct RFB route does not require capturing the MKS console.
    # Post the click: a synchronous SendMessage would wait for the modal dialog.
    w.u.PostMessageW(w.child(app.hwnd,'VMware 连接…'),0xf5,0,0)
    dialog=w.find_title('VMware 直连设置')
    edits=sorted((h for h in w.windows(dialog) if '.EDIT.' in w.class_name(h)),key=lambda h:w.rect(h)[1])
    if len(edits)!=3:raise RuntimeError('Cannot identify host, port and password controls')
    w.set_text(edits[0],config['host']);w.set_text(edits[1],str(config['port']))
    # NumericUpDown commits edited text on Enter. Invoke its actual validation
    # handler rather than relying on desktop focus during modal setup.
    w.u.SendMessageW(edits[1],0x102,13,0)
    w.set_text(edits[2],config['password'] if password is None else password)
    w.u.PostMessageW(w.child(dialog,'测试并保存连接'),0xf5,0,0)
    if should_connect:t.poll(lambda:dialog not in w.windows())
    else:
        try:message=t.poll(lambda:next((w.text(h) for h in w.windows(dialog) if '密码验证失败' in w.text(h) or '认证被拒绝' in w.text(h)),None))
        except TimeoutError:
            print('Dialog labels: '+repr([w.text(h) for h in w.windows(dialog) if '.STATIC.' in w.class_name(h)]),flush=True)
            raise
        w.u.SendMessageW(w.child(dialog,'取消'),0xf5,0,0)
        return message


def start(sample):
    t.set_sample(app,sample);before=received()
    app.button('倒计时后输入');w.focus(top)
    return before


def delta(before):return received()[len(before):].decode('ascii','replace')


try:
    app=t.App(StartDelay=2,KeyDelay=45)
    before=start('unconfigured123');status=app.done();time.sleep(.2)
    record('unconfigured_native_vmware_fails_explicitly','',delta(before),ok=delta(before)=='' and 'VMware 连接' in status,status=status)
    setup()
    sample='native123 ABCxyz 0123456789 !@#$%^&*()_+-=[]{};:\'",.<>/?\\|`~'
    before=start(sample);status=app.done(20);time.sleep(.3)
    record('production_real_vmware_ascii_case_punctuation',sample,delta(before),status=status)
    w.capture_window(app.hwnd,t.ART/'real-vmware-production-ui.png')

    # BIOS serial reports Enter as CR, independent of product normalization.
    sample='row1\r\nrow2\tend'
    before=start(sample);status=app.done();time.sleep(.2)
    record('production_real_vmware_multiline_tab_expansion','row1\rrow2    end',delta(before),status=status)

    before=start('safe-prefix 中文');status=app.done();time.sleep(.2)
    record('unsupported_chinese_is_rejected_before_any_character','',delta(before),ok=delta(before)=='' and '整段未发送' in status,status=status)

    sample='ABCDEFGHIJ'*12
    before=start(sample);t.poll(lambda:len(delta(before))>=8);app.button('停止（Esc）');status=app.done();time.sleep(.2);actual=delta(before);time.sleep(.2)
    record('real_vmware_stop_button_stops_typing','nonempty proper prefix',actual,ok=bool(actual) and sample.startswith(actual) and len(actual)<len(sample) and delta(before)==actual and '已取消' in status,status=status)
    before=start('aftercancel123');status=app.done();time.sleep(.2)
    record('real_vmware_shift_keys_released_after_cancel','aftercancel123',delta(before),status=status)

    before=received();t.set_sample(app,'wrongtarget123');app.button('倒计时后输入');w.focus(top)
    # Test guard with an intentionally mismatched host window title. No VM
    # configuration or other user's virtual machine is changed.
    w.set_text(top,'A different virtual machine - VMware Workstation')
    status=app.done();time.sleep(.2)
    record('real_vmware_name_mismatch_prevents_input','',delta(before),ok=delta(before)=='' and '名称不匹配' in status,status=status)
    w.set_text(top,title)
    before=start(sample);t.poll(lambda:len(delta(before))>=8)
    w.set_text(top,'A different virtual machine - VMware Workstation')
    status=app.done();time.sleep(.2);actual=delta(before);time.sleep(.2)
    record('real_vmware_title_change_stops_active_input','proper prefix',actual,ok=bool(actual) and sample.startswith(actual) and len(actual)<len(sample) and delta(before)==actual and '名称不匹配' in status,status=status)
    w.set_text(top,title)
    before=received();bad=setup(password='Wrong123',should_connect=False)
    record('real_vmware_wrong_password_rejected','',delta(before),ok=delta(before)=='' and ('密码验证失败' in bad or '认证被拒绝' in bad))
except Exception as ex:
    import traceback
    results.append(dict(name='harness_error',passed=False,error=repr(ex)))
    traceback.print_exc()
finally:
    w.set_text(top,title)
    if app:app.close()
    if backup is None:t.SETTINGS.unlink(missing_ok=True)
    else:t.SETTINGS.write_bytes(backup)
    report=dict(binary_sha256=hashlib.sha256((t.ROOT/'dist/TypeBridge.exe').read_bytes()).hexdigest(),real_vmware=True,vmware_version='17.6.4 build-24832109',guest='diskless BIOS keyboard receiver; not Windows',production_backend='RFB built-in VMware VNC',no_guest_tools=True,nested_vnc_verified=False,chinese_verified=False,tests=results)
    (folder/'production-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
if not results or not all(x['passed'] for x in results):raise SystemExit(1)

"""Drive the actual VMware Workstation window, read actual guest serial."""
from pathlib import Path
import json
import time
import winio as w
import run_dynamic as t

t.PREVIEW_ONLY=True
folder=t.ART/'real-vmware'
backup=t.SETTINGS.read_bytes() if t.SETTINGS.exists() else None
app=None
if '1.3.0.0\0'.encode('utf-16-le') not in (t.ROOT/'dist/TypeBridge.exe').read_bytes():
    raise RuntimeError('This diagnostic requires the historical v1.3.0 executable; it must not label a newer build as v1.3.0')
report=dict(real_vmware=True,guest='diskless BIOS keyboard receiver, not Windows',input_backend='production v1.3.0 native SendInput')
try:
    top=next(h for h in w.windows() if 'TypeBridge isolated keyboard test' in w.text(h))
    w.focus(top)
    children=[h for h in w.windows(top) if 'mks' in w.class_name(h).lower()]
    if not children:raise RuntimeError('No actual MKS console found')
    console=max(children,key=lambda h:(w.rect(h)[2]-w.rect(h)[0])*(w.rect(h)[3]-w.rect(h)[1]))
    sample='native123'
    before=(folder/'guest-input.log').read_bytes()
    app=t.App(StartDelay=2,KeyDelay=50)
    t.set_sample(app,sample)
    # Use the real button/countdown so Ctrl+Alt cannot ungrab VMware.
    app.button('倒计时后输入')
    w.focus(top);w.click(console)
    status=app.done(15);time.sleep(.3)
    actual=(folder/'guest-input.log').read_bytes()[len(before):].decode('ascii','replace')
    report.update(expected=sample,actual_guest_serial=actual,status=status,passed=sample==actual,window_class=w.class_name(console))
    print(json.dumps(report,ensure_ascii=True),flush=True)
except Exception as ex:
    import traceback
    report['error']=repr(ex);traceback.print_exc()
finally:
    if app:app.close()
    if backup is None:t.SETTINGS.unlink(missing_ok=True)
    else:t.SETTINGS.write_bytes(backup)
    (folder/'native-gui-result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')

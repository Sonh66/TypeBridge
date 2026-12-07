"""Actual host input APIs -> actual VMware MKS -> independent guest serial.

Use only the isolated diskless test VM. No VNC input is used by this test.
"""
import json
from pathlib import Path
import subprocess
import time
import winio as w
from run_dynamic import ART,ROOT

folder=ART/'real-vmware'
results=[]
top=next(h for h in w.windows() if w.text(h).startswith('TypeBridge isolated keyboard test - VMware'))
console=max((h for h in w.windows(top) if 'mks' in w.class_name(h).lower()),key=lambda h:(w.rect(h)[2]-w.rect(h)[0])*(w.rect(h)[3]-w.rect(h)[1]))


def serial():return (folder/'guest-input.log').read_bytes()


for backend in ['sendinput_vk','sendinput_scan','keybd_event','winrt_vk','winrt_scan','winrt_unicode']:
    w.focus(top);w.click(console);before=serial()
    path=folder/(backend+'-native-sender.json')
    process=subprocess.run([str(ART/'KeyboardInjectionProbe.exe'),backend,str(top),str(path)],capture_output=True,timeout=12)
    time.sleep(.4)
    sender=json.loads(path.read_text(encoding='utf-8-sig'))
    actual=serial()[len(before):].decode('ascii','replace')
    result=dict(backend=backend,expected=sender['sample'],actual_guest_serial=actual,passed=actual==sender['sample'],
        sender_error=sender['error'],real_vmware=True,guest='independent BIOS keyboard receiver; not Windows',used_vnc_for_input=False,installed_driver=False)
    results.append(result);print(json.dumps(result,ensure_ascii=True),flush=True)
report=dict(scope='actual host input APIs -> actual VMware 17.6.4 MKS -> guest COM1',tests=results,real_windows_guest_tested=False)
(folder/'native-backends-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
# Some paths are intentionally expected to fail: report observations, never
# relabel an empty result as successful input.
if len(results)!=6:raise SystemExit(1)

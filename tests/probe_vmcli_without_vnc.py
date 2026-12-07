"""Prove the installed keyboard CLI works with the VM's VNC disabled.

Headless, fixed disposable VM only; no host mouse/keyboard events. Restore
its exact original config after stopping it. Never touch an existing user VM.
"""
from pathlib import Path
import json
import re
import socket
import subprocess
import time

folder=Path(__file__).resolve().parent/'artifacts/real-vmware'
vmx=(folder/'keyboard-test.vmx').resolve()
config=json.loads((folder/'connection.json').read_text())
vmrun=r'D:\VMware\vmrun.exe'
vmcli=r'D:\VMware\vmcli.exe'
running=subprocess.run([vmrun,'-T','ws','list'],capture_output=True,check=True).stdout.decode('utf-8','replace')
if str(vmx) in running:raise RuntimeError('Isolated VM must already be stopped before changing this test config')
original=vmx.read_bytes()
text=original.decode('utf-8-sig')
if 'RemoteDisplay.vnc.enabled' not in text:raise RuntimeError('Expected isolated VM VNC property')
updated=re.sub(r'(?im)^RemoteDisplay\.vnc\.enabled\s*=.*$','RemoteDisplay.vnc.enabled = "FALSE"',text)
report=dict(real_vmware=True,scope='Installed vmcli directly, no product UI',vnc_enabled=False,installed_driver=False,host_input_events=False,tests=[])
started=False
try:
    vmx.write_text(updated,encoding='utf-8')
    subprocess.run([vmrun,'-T','ws','start',str(vmx),'nogui'],check=True,timeout=20);started=True
    time.sleep(.8)
    with socket.socket() as s:
        s.settimeout(1);report['vnc_port_accepts_connection']=s.connect_ex((config['host'],config['port']))==0
    sample='NoVNC Abc 019 !@#$%^&*()_+[]{};:\'",.<>/?\\|`~\nTab\tend'
    path=folder/'guest-input.log';before=path.read_bytes()
    result=subprocess.run([vmcli,str(vmx),'MKS','sendKeySequence',sample],capture_output=True,timeout=10)
    time.sleep(.3)
    actual=path.read_bytes()[len(before):].decode('ascii','replace')
    row=dict(expected=sample.replace('\n','\r'),actual=actual,passed=actual==sample.replace('\n','\r'),returncode=result.returncode,stderr=result.stderr.decode('utf-8','replace'))
    report['tests'].append(row)
    print(json.dumps(dict(vnc_enabled=False,vnc_port_accepts_connection=report['vnc_port_accepts_connection'],**row),ensure_ascii=True),flush=True)
finally:
    if started:subprocess.run([vmrun,'-T','ws','stop',str(vmx),'hard'],check=True,timeout=20)
    vmx.write_bytes(original)
    (folder/'vmcli-without-vnc-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
if report.get('vnc_port_accepts_connection') is not False or not report['tests'] or not all(t['passed'] for t in report['tests']):raise SystemExit(1)

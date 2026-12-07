"""VMware's installed CLI -> isolated guest keyboard -> actual serial log."""
from pathlib import Path
import json
import subprocess
import time

folder=Path(__file__).resolve().parent/'artifacts/real-vmware'
vmx=str((folder/'keyboard-test.vmx').resolve())
log=folder/'guest-input.log'
samples=['Abc 019 !@#$%^&*()_+-=[]{};:\'",.<>/?\\|`~',
         'a\nb','a\rb','a\tb','{ENTER}','<ENTER>','签退二维码']
rows=[]
for sample in samples:
    before=log.read_bytes()
    command=[r'D:\VMware\vmcli.exe',vmx,'MKS','sendKeySequence',sample]
    result=subprocess.run(command,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=10)
    time.sleep(.2)
    row=dict(input=sample,actual_bytes_hex=log.read_bytes()[len(before):].hex(),
        actual=log.read_bytes()[len(before):].decode('ascii','replace'),returncode=result.returncode,
        stdout=result.stdout,stderr=result.stderr,used_vnc=False,installed_driver=False)
    rows.append(row);print(json.dumps(row,ensure_ascii=True),flush=True)
(folder/'vmcli-sequence-report.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')

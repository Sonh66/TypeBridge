from pathlib import Path
import json
import subprocess
import time

folder=Path(__file__).resolve().parent/'artifacts/real-vmware'
vmx=str((folder/'keyboard-test.vmx').resolve())
log=folder/'guest-input.log'
cases=[
    ('list_single',[r'D:\VMware\vmcli.exe',vmx,'MKS','sendKeySequence','A']),
    ('list_pair',[r'D:\VMware\vmcli.exe',vmx,'MKS','sendKeySequence','bc']),
    ('quoted_path_and_text',r'D:\VMware\vmcli.exe "'+vmx+'" MKS sendKeySequence "Def"'),
    ('quoted_path_single',r'D:\VMware\vmcli.exe "'+vmx+'" MKS sendKeySequence "G"'),
    ('unquoted_path_single',r'D:\VMware\vmcli.exe '+vmx+' MKS sendKeySequence "H"'),
]
rows=[]
for name,args in cases:
    before=log.read_bytes()
    result=subprocess.run(args,capture_output=True,timeout=10)
    time.sleep(.2)
    row=dict(name=name,actual=log.read_bytes()[len(before):].decode('ascii','replace'),code=result.returncode,stdout=result.stdout.decode('utf-8','replace'),stderr=result.stderr.decode('utf-8','replace'))
    rows.append(row);print(json.dumps(row),flush=True)
(folder/'vmcli-arguments-report.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')

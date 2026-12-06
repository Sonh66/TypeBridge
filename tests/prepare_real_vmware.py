"""Prepare a disposable, diskless real-VMware keyboard test guest.

This 512-byte BIOS boot receiver is the test target, not a production helper.
It echoes BIOS keyboard input to a host serial log, so acceptance is measured
inside the actual VM rather than inferred from SendInput. Existing VMs and
their disks are never opened by this script.
"""
from pathlib import Path
import json
import secrets
import socket
import struct

ROOT=Path(__file__).resolve().parent.parent
OUT=ROOT/'tests/artifacts/real-vmware'
OUT.mkdir(parents=True,exist_ok=True)
code=bytearray(); labels={}; fixups=[]


def emit(data):code.extend(bytes.fromhex(data))
def label(name):labels[name]=len(code)
def branch(op,name,kind):
    emit(op);fixups.append((len(code),name,kind));code.extend(b'\0'*(1 if kind=='rel8' else 2))


emit('FA 31 C0 8E D8 8E C0 8E D0 BC 00 7C FB FC B8 03 00 CD 10')
emit('BA FB 03 B0 80 EE BA F8 03 B0 01 EE BA F9 03 30 C0 EE BA FB 03 B0 03 EE')
branch('BE','header','abs16');branch('E8','puts','rel16')
label('read');emit('31 C0 CD 16 84 C0');branch('74','read','rel8');branch('E8','putchar','rel16');branch('EB','read','rel8')
label('puts');emit('AC 84 C0');branch('74','puts_return','rel8');branch('E8','putchar','rel16');branch('EB','puts','rel8');label('puts_return');emit('C3')
label('putchar');emit('50 53 52 88 C4 BA FD 03')
label('serial_ready');emit('EC A8 20');branch('74','serial_ready','rel8')
emit('88 E0 BA F8 03 EE 5A 5B 58 50 53 B4 0E BB 07 00 CD 10 5B 58 C3')
label('header');code.extend(b'TypeBridge real VMware keyboard receiver\r\nREADY\r\n>\0')
for offset,name,kind in fixups:
    value=labels[name]+0x7c00 if kind=='abs16' else labels[name]-(offset+(1 if kind=='rel8' else 2))
    encoded=struct.pack('<b' if kind=='rel8' else '<H' if kind=='abs16' else '<h',value)
    code[offset:offset+len(encoded)]=encoded
if len(code)>510:raise RuntimeError('Boot receiver exceeds one sector')
image=code+bytes(510-len(code))+b'\x55\xaa'+bytes(1474560-512)
(OUT/'keyboard.img').write_bytes(image)
with socket.socket() as s:
    s.bind(('127.0.0.1',0));port=s.getsockname()[1]
password=secrets.token_urlsafe(12)[:8]
values={
 '.encoding':'UTF-8','config.version':'8','virtualHW.version':'19',
 'displayName':'TypeBridge isolated keyboard test','guestOS':'other','memsize':'32','numvcpus':'1',
 'firmware':'bios','bios.bootOrder':'floppy','floppy0.present':'TRUE','floppy0.startConnected':'TRUE',
 'floppy0.fileType':'file','floppy0.fileName':str(OUT/'keyboard.img'),
 'ide0:0.present':'FALSE','ethernet0.present':'FALSE','usb.present':'FALSE','sound.present':'FALSE',
 'serial0.present':'TRUE','serial0.startConnected':'TRUE','serial0.fileType':'file',
 'serial0.fileName':str(OUT/'guest-input.log'),'serial0.yieldOnMsrRead':'TRUE',
 'RemoteDisplay.vnc.enabled':'TRUE','RemoteDisplay.vnc.ip':'127.0.0.1','RemoteDisplay.vnc.port':str(port),
 'RemoteDisplay.vnc.password':password,'uuid.action':'create','msg.autoAnswer':'TRUE',
}
vmx=OUT/'keyboard-test.vmx'
vmx.write_text(''.join('%s = "%s"\n'%(k,v) for k,v in values.items()),encoding='utf-8')
(OUT/'connection.json').write_text(json.dumps(dict(host='127.0.0.1',port=port,password=password,vmx=str(vmx))),encoding='utf-8')
print('Prepared isolated VM:',vmx)
print('Keyboard acceptance evidence:',OUT/'guest-input.log')
print('VNC bind: loopback only; credentials stored only in ignored test artifacts.')

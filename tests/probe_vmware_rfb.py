"""Reference RFB keyboard probe against the real isolated VMware test VM."""
from pathlib import Path
import json
import socket
import struct
import time
from Crypto.Cipher import DES

ROOT=Path(__file__).resolve().parent/'artifacts/real-vmware'
config=json.loads((ROOT/'connection.json').read_text())


def read(sock,n):
    data=b''
    while len(data)<n:
        chunk=sock.recv(n-len(data))
        if not chunk:raise EOFError('VNC connection closed')
        data+=chunk
    return data


with socket.create_connection((config['host'],config['port']),timeout=5) as s:
    s.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
    version=read(s,12)
    minor=int(version[8:11]);modern=minor>=7
    s.sendall(b'RFB 003.008\n' if minor>=8 else b'RFB 003.007\n' if modern else b'RFB 003.003\n')
    if modern:
        count=read(s,1)[0];types=read(s,count)
        if 2 not in types:raise RuntimeError('Expected authenticated VMware VNC server')
        s.sendall(b'\x02')
    else:
        if struct.unpack('!I',read(s,4))[0]!=2:raise RuntimeError('Expected VNC authentication')
    challenge=read(s,16)
    password=config['password'].encode('latin-1')[:8].ljust(8,b'\0')
    key=bytes(int(format(b,'08b')[::-1],2) for b in password)
    s.sendall(DES.new(key,DES.MODE_ECB).encrypt(challenge))
    if read(s,4)!=b'\0'*4:raise RuntimeError('VNC authentication rejected')
    s.sendall(b'\x01')
    init=read(s,24);name=read(s,struct.unpack('!I',init[20:24])[0]).decode('utf-8','replace')
    before=(ROOT/'guest-input.log').read_bytes()
    sample='rfbabc123'
    for char in sample:
        for down in (1,0):
            s.sendall(struct.pack('!BB2xI',4,down,ord(char)))
            time.sleep(.025)
    time.sleep(.3)
    after=(ROOT/'guest-input.log').read_bytes()
    actual=after[len(before):].decode('ascii','replace')
    report=dict(server_version=version.decode().strip(),server_name=name,expected=sample,actual_guest_serial=actual,passed=actual==sample,real_vmware=True,guest='BIOS boot keyboard receiver, not a Windows guest',no_guest_tools=True)
    (ROOT/'rfb-reference-result.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report),flush=True)

"""Loopback-only RFB 3.8 test endpoint. No VM or remote Windows is claimed.

The official unmodified noVNC client connects over real WebSocket frames. This
server records actual RFB KeyEvent messages; it never receives expected text.
"""
import base64
import hashlib
import json
from pathlib import Path
import socket
import struct
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = Path(__file__).resolve().parent


class State:
    def __init__(self, key_sink=None):
        self.lock = threading.Lock()
        self.text = ''
        self.events = []
        self.connected = 0
        self.errors = []
        self.key_sink = key_sink

    def reset(self):
        with self.lock:
            self.text = ''
            self.events = []

    def key(self, down, keysym):
        import time
        with self.lock:
            self.events.append({'down': down, 'keysym': keysym, 'at': time.monotonic()})
            if down and keysym == 0xff0d:
                self.text += '\n'
            elif down and keysym == 0xff09:
                self.text += '\t'
            elif down and keysym == 0xff08:
                self.text = self.text[:-1]
            elif down and 32 <= keysym <= 0xff:
                self.text += chr(keysym)
            elif down and keysym & 0xff000000 == 0x01000000:
                cp = keysym & 0x00ffffff
                if cp <= 0x10ffff:
                    self.text += chr(cp)
        # A relay sees only the received key events, never an expected string.
        # Call outside the state lock so a slow second hop cannot block reads.
        if self.key_sink:
            self.key_sink(down, keysym)

    def snapshot(self):
        with self.lock:
            return dict(text=self.text, events=list(self.events), connected=self.connected, errors=list(self.errors))


class WebSocket:
    def __init__(self, reader, writer):
        self.reader, self.writer = reader, writer
        self.buffer = bytearray()

    def raw_read(self, n):
        buf = self.reader.read(n)
        if len(buf) != n:
            raise EOFError('WebSocket closed')
        return buf

    def frame(self):
        a, b = self.raw_read(2)
        op, size = a & 15, b & 127
        if size == 126:
            size = struct.unpack('!H', self.raw_read(2))[0]
        elif size == 127:
            size = struct.unpack('!Q', self.raw_read(8))[0]
        if size > 4_000_000:
            raise ValueError('Frame too large')
        mask = self.raw_read(4) if b & 128 else None
        data = self.raw_read(size)
        if mask:
            data = bytes(c ^ mask[i % 4] for i, c in enumerate(data))
        if op == 8:
            raise EOFError('WebSocket close frame')
        if op == 9:
            self.send(data, 10)
            return b''
        if op in (0, 2):
            return data
        raise ValueError('Unsupported WebSocket opcode %s' % op)

    def read(self, n):
        while len(self.buffer) < n:
            self.buffer.extend(self.frame())
        data = bytes(self.buffer[:n])
        del self.buffer[:n]
        return data

    def send(self, data, op=2):
        size = len(data)
        header = bytes([0x80 | op, size]) if size < 126 else bytes([0x80 | op, 126]) + struct.pack('!H', size) if size < 65536 else bytes([0x80 | op, 127]) + struct.pack('!Q', size)
        self.writer.write(header + data)
        self.writer.flush()


def session(ws, state):
    ws.send(b'RFB 003.008\n')
    version = ws.read(12)
    if version != b'RFB 003.008\n':
        raise ValueError('Unexpected RFB version %r' % version)
    ws.send(b'\x01\x01')  # One security type: None, on loopback only.
    if ws.read(1) != b'\x01':
        raise ValueError('Security type not selected')
    ws.send(b'\0\0\0\0')
    ws.read(1)  # ClientInit
    pixel_format = struct.pack('!BBBBHHHBBB3x', 32, 24, 0, 1, 255, 255, 255, 16, 8, 0)
    name = b'TypeBridge simulated RFB endpoint (not Windows)'
    ws.send(struct.pack('!HH', 800, 400) + pixel_format + struct.pack('!I', len(name)) + name)
    with state.lock:
        state.connected += 1
    sent_frame = False
    while True:
        kind = ws.read(1)[0]
        if kind == 0:  # SetPixelFormat
            ws.read(19)
        elif kind == 2:  # SetEncodings
            _, count = struct.unpack('!BH', ws.read(3))
            ws.read(count * 4)
        elif kind == 3:  # FramebufferUpdateRequest
            ws.read(9)
            if not sent_frame:
                # A real raw framebuffer. Pixel changes are irrelevant to key decoding.
                data = b'\0\0' + struct.pack('!H', 1) + struct.pack('!HHHHi', 0, 0, 800, 400, 0) + bytes([32, 32, 32, 0]) * 800 * 400
                ws.send(data)
                sent_frame = True
        elif kind == 4:  # KeyEvent
            down, keysym = struct.unpack('!B2xI', ws.read(7))
            state.key(bool(down), keysym)
        elif kind == 5:  # PointerEvent
            ws.read(5)
        elif kind == 6:  # ClientCutText is explicitly NOT treated as keyboard input.
            size = struct.unpack('!3xI', ws.read(7))[0]
            if size > 4_000_000:
                raise ValueError('Clipboard too large')
            ws.read(size)
        else:
            raise ValueError('Unexpected RFB client message %s' % kind)


def start_server(port=0, key_sink=None):
    state = State(key_sink)

    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(ROOT), **kwargs)

        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path == '/state':
                data = json.dumps(state.snapshot(), ensure_ascii=True).encode()
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            elif self.path == '/websock':
                key = self.headers['Sec-WebSocket-Key']
                accept = base64.b64encode(hashlib.sha1((key + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()).decode()
                self.send_response(101)
                self.send_header('Upgrade', 'websocket')
                self.send_header('Connection', 'Upgrade')
                self.send_header('Sec-WebSocket-Accept', accept)
                if 'binary' in self.headers.get('Sec-WebSocket-Protocol', ''):
                    self.send_header('Sec-WebSocket-Protocol', 'binary')
                self.end_headers()
                try:
                    session(WebSocket(self.rfile, self.wfile), state)
                except (EOFError, ConnectionError, socket.timeout):
                    pass
                except Exception as ex:
                    with state.lock:
                        state.errors.append(repr(ex))
            else:
                super().do_GET()

    server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, state


if __name__ == '__main__':
    import time
    s, _ = start_server(8765)
    print('http://127.0.0.1:8765/console.html', flush=True)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        s.shutdown()

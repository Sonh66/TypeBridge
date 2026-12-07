"""Win32 automation of the real app UI, not an engine mock."""
import ctypes as C
from ctypes import wintypes as W
import time

u, k = C.WinDLL('user32', use_last_error=True), C.WinDLL('kernel32', use_last_error=True)


def declare(dll, name, result, *args):
    f = getattr(dll, name)
    f.restype, f.argtypes = result, args
    return f


EnumProc = C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
declare(u, 'EnumWindows', W.BOOL, EnumProc, W.LPARAM)
declare(u, 'EnumChildWindows', W.BOOL, W.HWND, EnumProc, W.LPARAM)
declare(u, 'GetWindowTextW', C.c_int, W.HWND, W.LPWSTR, C.c_int)
declare(u, 'GetClassNameW', C.c_int, W.HWND, W.LPWSTR, C.c_int)
declare(u, 'SendMessageW', W.LPARAM, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
declare(u, 'SendMessageTimeoutW', W.LPARAM, W.HWND, W.UINT, W.WPARAM, W.LPARAM, W.UINT, W.UINT, C.POINTER(C.c_size_t))
declare(u, 'PostMessageW', W.BOOL, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
declare(u, 'SetForegroundWindow', W.BOOL, W.HWND)
declare(u, 'GetForegroundWindow', W.HWND)
declare(u, 'IsWindowEnabled', W.BOOL, W.HWND)
declare(u, 'ShowWindow', W.BOOL, W.HWND, C.c_int)
declare(u, 'GetWindowRect', W.BOOL, W.HWND, C.POINTER(W.RECT))
declare(u, 'SetCursorPos', W.BOOL, C.c_int, C.c_int)
declare(u, 'GetWindowThreadProcessId', W.DWORD, W.HWND, C.POINTER(W.DWORD))
declare(u, 'GetParent', W.HWND, W.HWND)
declare(u, 'GetDlgCtrlID', C.c_int, W.HWND)
declare(u, 'OpenClipboard', W.BOOL, W.HWND)
declare(u, 'EmptyClipboard', W.BOOL)
declare(u, 'CloseClipboard', W.BOOL)
declare(u, 'GetClipboardData', W.HANDLE, W.UINT)
declare(u, 'SetClipboardData', W.HANDLE, W.UINT, W.HANDLE)
declare(u, 'OpenInputDesktop', W.HANDLE, W.DWORD, W.BOOL, W.DWORD)
declare(u, 'CloseDesktop', W.BOOL, W.HANDLE)
declare(u, 'SetThreadDpiAwarenessContext', W.HANDLE, W.HANDLE)
# Mouse-hook positions and screenshots are physical pixels. Keep all window
# rectangles and cursor coordinates in that same space on scaled displays.
u.SetThreadDpiAwarenessContext(C.c_void_p(-4))
declare(k, 'GlobalAlloc', W.HGLOBAL, W.UINT, C.c_size_t)
declare(k, 'GlobalLock', W.LPVOID, W.HGLOBAL)
declare(k, 'GlobalUnlock', W.BOOL, W.HGLOBAL)
declare(k, 'GlobalFree', W.HGLOBAL, W.HGLOBAL)


class MOUSE(C.Structure):
    _fields_ = [('x', W.LONG), ('y', W.LONG), ('data', W.DWORD), ('flags', W.DWORD), ('time', W.DWORD), ('extra', C.c_size_t)]


class KEY(C.Structure):
    _fields_ = [('vk', W.WORD), ('scan', W.WORD), ('flags', W.DWORD), ('time', W.DWORD), ('extra', C.c_size_t)]


class UNION(C.Union):
    _fields_ = [('mouse', MOUSE), ('key', KEY)]


class INPUT(C.Structure):
    _fields_ = [('type', W.DWORD), ('value', UNION)]


declare(u, 'SendInput', W.UINT, W.UINT, C.POINTER(INPUT), C.c_int)


def send(*events):
    a = (INPUT * len(events))(*events)
    n = u.SendInput(len(a), a, C.sizeof(INPUT))
    if n != len(a):
        raise RuntimeError('Driver SendInput failed %s/%s' % (n, len(a)))


def key(vk, up=False):
    e = INPUT(type=1)
    e.value.key = KEY(vk=vk, flags=2 if up else 0)
    return e


def press(vk):
    send(key(vk), key(vk, True))


def hotkey():
    send(key(0x11), key(0x12), key(0x56))
    time.sleep(.04)
    send(key(0x56, True), key(0x12, True), key(0x11, True))


def text(hwnd):
    buf = C.create_unicode_buffer(10000)
    # WM_GETTEXT also reads cross-process WinForms child control text.
    result=C.c_size_t()
    # Enumerating an unrelated hung application must not freeze all tests.
    u.SendMessageTimeoutW(hwnd,13,len(buf),C.addressof(buf),0x22,250,C.byref(result))
    return buf.value


def class_name(hwnd):
    buf = C.create_unicode_buffer(256)
    u.GetClassNameW(hwnd, buf, len(buf))
    return buf.value


def windows(parent=None):
    out = []
    @EnumProc
    def cb(hwnd, _):
        out.append(hwnd)
        return True
    if parent:
        u.EnumChildWindows(parent, cb, 0)
    else:
        u.EnumWindows(cb, 0)
    return out


def find_title(title, timeout=6, prefix=False):
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        for h in windows():
            if text(h) == title or (prefix and text(h).startswith(title)):
                return h
        time.sleep(.04)
    raise TimeoutError('Window not found: ' + title)


def child(parent, label):
    for h in windows(parent):
        if text(h) == label:
            return h
    raise LookupError(label)


def set_text(hwnd, value):
    buf = C.create_unicode_buffer(value)
    u.SendMessageW(hwnd, 12, 0, C.addressof(buf))


def rect(hwnd):
    r = W.RECT()
    if not u.GetWindowRect(hwnd, C.byref(r)):
        raise RuntimeError('GetWindowRect failed')
    return r.left, r.top, r.right, r.bottom


def click_at(x, y):
    u.SetCursorPos(x, y)
    down, up = INPUT(), INPUT()
    down.value.mouse.flags = 2
    up.value.mouse.flags = 4
    send(down, up)
    time.sleep(.08)


def click(hwnd):
    l, t, r, b = rect(hwnd)
    click_at((l+r)//2, (t+b)//2)


def focus(hwnd):
    u.ShowWindow(hwnd, 9)
    u.SetForegroundWindow(hwnd)
    time.sleep(.08)
    if u.GetForegroundWindow() != hwnd:
        # Foreground lock requires the caller to have received recent input.
        # A real Alt tap followed by activation is ordinary desktop automation.
        press(0x12)
        u.SetForegroundWindow(hwnd)
        time.sleep(.08)
    if u.GetForegroundWindow() != hwnd:
        l,t,r,b=rect(hwnd)
        click_at(l+60,t+15)
        time.sleep(.1)
    if u.GetForegroundWindow() != hwnd:
        raise RuntimeError('Could not focus test window; target=%s %r rect=%r foreground=%s %r last_error=%s' % (hwnd,text(hwnd),rect(hwnd),u.GetForegroundWindow(),text(u.GetForegroundWindow()),C.get_last_error()))


def set_clipboard(value):
    data = value.encode('utf-16-le') + b'\0\0'
    handle = k.GlobalAlloc(0x42, len(data))
    if not handle:
        raise MemoryError('GlobalAlloc')
    ptr = k.GlobalLock(handle)
    C.memmove(ptr, data, len(data))
    k.GlobalUnlock(handle)
    for _ in range(30):
        if u.OpenClipboard(None):
            break
        time.sleep(.02)
    else:
        k.GlobalFree(handle)
        raise RuntimeError('Clipboard is busy')
    try:
        if not u.EmptyClipboard() or not u.SetClipboardData(13, handle):
            raise RuntimeError('SetClipboardData failed')
    finally:
        u.CloseClipboard()


def blank_clipboard():
    if not u.OpenClipboard(None):
        raise RuntimeError('Clipboard busy')
    try:
        u.EmptyClipboard()
    finally:
        u.CloseClipboard()


def desktop_status():
    desktop=u.OpenInputDesktop(0,False,1)
    error=C.get_last_error() if not desktop else 0
    foreground=u.GetForegroundWindow()
    if desktop:
        u.CloseDesktop(desktop)
    clipboard=bool(u.OpenClipboard(None))
    clipboard_error=C.get_last_error() if not clipboard else 0
    if clipboard:
        u.CloseClipboard()
    return dict(input_desktop_accessible=bool(desktop),input_desktop_error=error,foreground_window_available=bool(foreground),clipboard_accessible=clipboard,clipboard_error=clipboard_error)


def capture_window(hwnd, path):
    from PIL import ImageGrab
    # Match physical screenshot coordinates to GetWindowRect on scaled displays.
    previous=u.SetThreadDpiAwarenessContext(C.c_void_p(-4))
    try:
        ImageGrab.grab(bbox=rect(hwnd)).save(path)
    finally:
        if previous:u.SetThreadDpiAwarenessContext(previous)


def terminate_app(hwnd, process):
    # WM_QUERYENDSESSION does not model the tray's Exit. Invoke the real tray
    # exit through normal process close is awkward; the test owns this process.
    process.terminate()
    process.wait(timeout=5)

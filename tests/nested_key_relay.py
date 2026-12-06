"""Simulated intermediate remote Windows keyboard boundary.

Input is ONLY actual RFB key-down/up events from the first server. Each becomes
a DOM keyboard event in an independent real noVNC browser through CDP. It never
receives a sample string and never calls rfb.sendKey/insertText. This models a
second console client, not an installed Windows VM or hypervisor.
"""
import time


class NestedKeyRelay:
    def __init__(self, cdp, delay_pattern=(.003, .008, .015), drop_keysym=None):
        self.cdp = cdp
        self.delay_pattern = delay_pattern
        self.drop_keysym = drop_keysym
        self.dropped = False
        self.modifiers = 0
        self.held_codes = set()
        self.events = []

    @staticmethod
    def identify(keysym):
        special = {
            0xff0d: ('Enter', 'Enter', 13, 0, 0),
            0xff09: ('Tab', 'Tab', 9, 0, 0),
            0xff08: ('Backspace', 'Backspace', 8, 0, 0),
            0xff1b: ('Escape', 'Escape', 27, 0, 0),
            0xffe1: ('Shift', 'ShiftLeft', 16, 1, 8),
            0xffe2: ('Shift', 'ShiftRight', 16, 2, 8),
            0xffe3: ('Control', 'ControlLeft', 17, 1, 2),
            0xffe4: ('Control', 'ControlRight', 17, 2, 2),
            0xffe9: ('Alt', 'AltLeft', 18, 1, 1),
            0xffea: ('Alt', 'AltRight', 18, 2, 1),
            0xffeb: ('Meta', 'MetaLeft', 91, 1, 4),
            0xffec: ('Meta', 'MetaRight', 92, 2, 4),
        }
        if keysym in special:
            return special[keysym]
        if keysym & 0xff000000 == 0x01000000:
            cp=keysym & 0x00ffffff
            if cp<=0x10ffff:
                # Simulated remote Windows preserves the received Unicode key.
                # This models a Unicode-capable boundary, not raw-only VMware.
                return chr(cp), '', 231, 0, 0
        if not 32 <= keysym < 127:
            raise ValueError('Simulated US keyboard cannot map RFB keysym %s' % keysym)
        key = chr(keysym)
        if key.isalpha():
            return key, 'Key' + key.upper(), ord(key.upper()), 0, 0
        if key.isdigit():
            return key, 'Digit' + key, ord(key), 0, 0
        shifted_digits = ')!@#$%^&*('
        if key in shifted_digits:
            digit = str(shifted_digits.index(key))
            return key, 'Digit' + digit, ord(digit), 0, 0
        pairs = [
            ('-_' , 'Minus', 189), ('=+', 'Equal', 187),
            ('[{', 'BracketLeft', 219), (']}', 'BracketRight', 221),
            ('\\|', 'Backslash', 220), (';:', 'Semicolon', 186),
            ('\'"', 'Quote', 222), (',<', 'Comma', 188),
            ('.>', 'Period', 190), ('/?', 'Slash', 191), ('`~', 'Backquote', 192),
        ]
        if key == ' ':
            return key, 'Space', 32, 0, 0
        for chars, code, vk in pairs:
            if key in chars:
                return key, code, vk, 0, 0
        raise ValueError('Unmapped printable key %r' % key)

    def forward(self, down, keysym):
        if down and keysym == self.drop_keysym and not self.dropped:
            self.dropped = True
            self.events.append(dict(down=down, keysym=keysym, dropped_for_negative_test=True))
            return
        key, code, vk, location, bit = self.identify(keysym)
        if bit:
            if down:
                self.modifiers |= bit
            else:
                self.modifiers &= ~bit
        payload = dict(type='keyDown' if down else 'keyUp', key=key, code=code,
                       windowsVirtualKeyCode=vk, nativeVirtualKeyCode=vk,
                       location=location, modifiers=self.modifiers)
        # noVNC uses the actual keyboard event handler, not a protocol helper.
        self.cdp.send('Input.dispatchKeyEvent', payload)
        if down:
            self.held_codes.add(code)
        else:
            self.held_codes.discard(code)
        self.events.append(dict(down=down, keysym=keysym, key=key, code=code, at=time.monotonic()))
        if self.delay_pattern:
            time.sleep(self.delay_pattern[(len(self.events)-1) % len(self.delay_pattern)])

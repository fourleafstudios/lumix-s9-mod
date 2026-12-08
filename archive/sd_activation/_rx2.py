import os as _os
_ROOT = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", ".."))
_D = _os.path.join(_ROOT, "archive", "sd_activation", "dist_txt_card")
import sys, io, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.argv=['x']
import mlprores as mp
from xmodem import XMODEM

payload = _os.path.join(_D, 'S9_MENU.TXT').read()
print('payload %d B' % len(payload))

c, port = mp._open_console('COM3')

def getc(size, timeout=1):
    end = time.time() + timeout
    while time.time() < end:
        d = c.read(0.15, 0.02)
        if d:
            return d[:size]
    return None

def putc(data, timeout=1):
    c.write(bytes(data))
    return len(data)

try:
    mp._cmd(c, '', 0.5)
    c.write('rx A:' + chr(92) + 'S9_MENU.TXT' + chr(13))
    time.sleep(0.8)
    print('banner:', repr(c.read(1.2, 0.2)[:120]))
    modem = XMODEM(getc, putc)
    ok = modem.send(io.BytesIO(payload), retry=20)
    print('xmodem ->', ok)
    time.sleep(2.0)
    print('after:', repr(c.read(4.0, 0.5)[:400]))
finally:
    c.close()

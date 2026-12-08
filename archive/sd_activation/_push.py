import os as _os
_ROOT = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", ".."))
_D = _os.path.join(_ROOT, "archive", "sd_activation", "dist_txt_card")
import sys, io, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.argv=['x']
import mlprores as mp
from xmodem import XMODEM
BS = chr(92)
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

files = ['S9_0B.TXT', 'S9_NR0.TXT', 'S9AUTO.TXT']
try:
    mp._cmd(c, '', 0.5)
    for fn in files:
        payload = open(_os.path.join(_D, fn), 'rb').read()
        c.write('rx A:' + BS + fn + chr(13))
        time.sleep(0.8)
        c.read(1.0, 0.2)
        modem = XMODEM(getc, putc)
        ok = modem.send(io.BytesIO(payload), retry=20)
        print('%-16s %5d B -> %s' % (fn, len(payload), ok))
        time.sleep(0.6)
        c.read(0.8, 0.2)
finally:
    c.close()

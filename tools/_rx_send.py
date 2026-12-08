import sys, io, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.argv=['x']
import mlprores as mp
from xmodem import XMODEM

lines = [
    'echo MOOD-TEST-BEGIN',
    'eq 11e5b4000 0011223344556677',
    'dq 11e5b4000',
    'echo MOOD-TEST-END',
]
payload = (chr(13).join(lines) + chr(13)).encode('ascii')

c, port = mp._open_console('COM3')
def getc(size, timeout=1):
    d = c.read(timeout, 0.05)
    return d if d else None
def putc(data, timeout=1):
    c.write(bytes(data))
try:
    mp._cmd(c, '', 0.5)
    c.write('rx A:' + chr(92) + 'T.TXT' + chr(13))
    time.sleep(0.5)
    print('banner:', repr(c.read(1.0, 0.15)))
    modem = XMODEM(getc, putc)
    ok = modem.send(io.BytesIO(payload), retry=15)
    print('xmodem ->', ok)
    time.sleep(1.5)
    print('after:', repr(c.read(3.0, 0.4)))
finally:
    c.close()
import sys, io, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.argv=['x']
import mlprores as mp
BS = chr(92)
lines = ['echo W-BEGIN', 'wait 3000', 'echo W-END']
payload = (chr(13).join(lines) + chr(13)).encode('ascii')
c, port = mp._open_console('COM3')
from xmodem import XMODEM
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
    c.write('rx A:' + BS + 'W.TXT' + chr(13))
    time.sleep(0.8)
    c.read(1.0, 0.2)
    print('xmodem', XMODEM(getc, putc).send(io.BytesIO(payload), retry=15))
    time.sleep(0.8)
    c.read(0.8, 0.2)
    # 同步测：直接下发 script，记录两点之间的时间
    t0 = time.time()
    c.write('script A:' + BS + 'W.TXT' + chr(13))
    marks = []
    buf = bytearray()
    while time.time() - t0 < 12:
        d = c.read(0.2, 0.05)
        if d:
            buf += d
            now = time.time() - t0
            s = bytes(buf)
            if b'W-BEGIN' in s and not any(m[0]=='BEGIN' for m in marks):
                marks.append(('BEGIN', now))
            if b'W-END' in s and not any(m[0]=='END' for m in marks):
                marks.append(('END', now))
                break
    for m in marks:
        print('%-6s @ %.2fs' % m)
finally:
    c.close()

import sys, io, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.argv=['x']
import mlprores as mp
c, port = mp._open_console('COM3')
try:
    mp._cmd(c, '', 0.5)
    c.write('rx A:\\\\T.TXT' + chr(13))
    t0 = time.time()
    buf = bytearray()
    while time.time() - t0 < 6:
        ch = c.read(0.4, 0.15)
        if ch:
            buf += ch
            if len(buf) > 400:
                break
finally:
    c.close()
print(repr(bytes(buf)))
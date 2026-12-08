import sys, io, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.argv=['x']
import mlprores as mp
BS = chr(92)
c, port = mp._open_console('COM3')
try:
    mp._cmd(c, '', 0.5)
    c.write('script A:' + BS + 'S9_MENU.TXT' + chr(13))
    t0 = time.time()
    buf = bytearray()
    while time.time() - t0 < 70:
        d = c.read(0.6, 0.2)
        if d:
            buf += d
            sys.stdout.write(d.decode('utf-8','replace'))
            sys.stdout.flush()
finally:
    c.close()
print()
print('=== total %d B, %.1f s ===' % (len(buf), time.time()-t0))

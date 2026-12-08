import sys, io, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.argv=['x']
import mlprores as mp
BS = chr(92)
c, port = mp._open_console('COM3')
try:
    mp._cmd(c, '', 0.5)
    t0 = time.time()
    c.write('script A:' + BS + 'W.TXT' + chr(13))
    buf = bytearray()
    while time.time() - t0 < 15:
        d = c.read(0.25, 0.08)
        if d:
            buf += d
            print('[%5.2fs] %r' % (time.time()-t0, d.decode('utf-8','replace')))
finally:
    c.close()

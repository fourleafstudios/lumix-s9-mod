import sys, io, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.argv=['x']
import mlprores as mp
BS = chr(92)
c, port = mp._open_console('COM3')
try:
    mp._cmd(c, '', 0.5)
    t0 = time.time()
    c.write('script A:' + BS + 'S9AUTO.TXT' + chr(13))
    buf = bytearray()
    done = False
    last = 0
    while time.time() - t0 < 150:
        d = c.read(0.5, 0.15)
        if d:
            buf += d
            last = time.time() - t0
            if b'S9AUTO-END' in bytes(buf):
                done = True
                break
        elif time.time() - t0 - last > 30:
            break
    print('done=%s  %.1f s  %d B' % (done, time.time()-t0, len(buf)))
finally:
    c.close()

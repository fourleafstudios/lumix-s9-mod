import sys, io, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.argv=['x']
import mlprores as mp
BS = chr(92)
c, port = mp._open_console('COM3')
try:
    mp._cmd(c, '', 0.5)
    # 先复位到原厂，确保是从零开始验证
    c.write('script A:' + BS + 'S9AUTO.TXT' + chr(13))
    t0 = time.time()
    buf = bytearray()
    lastlen = 0
    while time.time() - t0 < 200:
        d = c.read(0.8, 0.25)
        if d:
            buf += d
            lastlen = time.time() - t0
        txt = buf.decode('utf-8','replace')
        if 'S9AUTO-END' in txt:
            break
        if time.time() - t0 - lastlen > 25:
            break
    print(txt[-1500:])
    print('=== %.1f s, %d B ===' % (time.time()-t0, len(buf)))
finally:
    c.close()

import sys, time
sys.argv=['x']
import mlconsole as C
c = C.Console('COM3', 115200, trace=False)
raw = bytearray()
try:
    t0 = time.time()
    while time.time() - t0 < 12:
        ch = c.read(0.5, 0.2)
        if ch:
            raw += ch
finally:
    c.close()
print('bytes=%d' % len(raw))
print(repr(bytes(raw[:800])))
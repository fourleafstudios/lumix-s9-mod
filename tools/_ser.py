import sys, time
sys.argv = ['x']
import mlconsole as C

c = C.Console('COM3', 115200, trace=False)
try:
    c.write(chr(13))
    time.sleep(0.3)
    c.write(chr(13))
    t0 = time.time()
    while time.time() - t0 < 6:
        ch = c.read(0.5, 0.2)
        if ch:
            sys.stdout.write(repr(ch.decode('utf-8','replace')))
            sys.stdout.flush()
        else:
            sys.stdout.write('.')
            sys.stdout.flush()
finally:
    c.close()
print()
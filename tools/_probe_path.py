import sys, time
sys.argv=['x']
import mlconsole as C
c = C.Console('COM3', 115200, trace=False)
try:
    for cmd in ['version', 'sx A:\\MOOD\\LIST.TXT']:
        c.write(cmd + chr(13))
        out = c.read(4.0, 0.4)
        print('=== ' + cmd + '  -> ' + repr(out.decode('utf-8','replace')))
finally:
    c.close()
import sys, io, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.argv=['x']
import mlprores as mp
BS = chr(92)
c, port = mp._open_console('COM3')
try:
    mp._cmd(c, '', 0.5)
    for p in ['T.TXT', 'A:' + BS + 'T.TXT', 'A:' + BS + 'MOOD' + BS + 'T.TXT']:
        cmd = 'script ' + p
        print('#### ' + cmd)
        print(repr(mp._cmd(c, cmd, 3.0)))
finally:
    c.close()
import sys, io, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.argv=['x']
import mlprores as mp
BS = chr(92)
c, port = mp._open_console('COM3')
try:
    mp._cmd(c, '', 0.5)
    for cmd in ['echo hello', 'script A:' + BS, 'script A:' + BS + 'MOOD', 'ls A:' + BS + 'T.TXT']:
        print('#### ' + cmd)
        print(repr(mp._cmd(c, cmd, 2.0)))
finally:
    c.close()
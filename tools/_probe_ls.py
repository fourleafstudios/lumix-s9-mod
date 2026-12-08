import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.argv=['x']
import mlprores as mp
BS = chr(92)
c, port = mp._open_console('COM3')
try:
    mp._cmd(c, '', 0.4)
    cmds = [
        'ls A:' + BS,
        'ls A:' + BS + 'MOOD',
        'ls A:' + BS + 'MOOD' + BS + 'LIST.TXT',
        'ls A:/MOOD/LIST.TXT',
    ]
    for cmd in cmds:
        print('#### ' + cmd)
        print(repr(mp._cmd(c, cmd, 2.5)))
finally:
    c.close()
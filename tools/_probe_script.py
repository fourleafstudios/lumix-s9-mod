import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.argv=['x']
import mlprores as mp
BS = chr(92)
c, port = mp._open_console('COM3')
try:
    mp._cmd(c, '', 0.4)
    cmds = [
        'script A:' + BS + 'S9AUTO.BIN',
        'script A:/S9AUTO.BIN',
        'script S9AUTO.BIN',
        'script ' + BS + 'S9AUTO.BIN',
    ]
    for cmd in cmds:
        print('#### ' + cmd)
        print(repr(mp._cmd(c, cmd, 2.5)))
finally:
    c.close()
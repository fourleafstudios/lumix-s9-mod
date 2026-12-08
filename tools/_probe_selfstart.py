import sys, io, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.argv=['x']
import mlprores as mp
c, port = mp._open_console('COM3')
try:
    mp._cmd(c, '', 0.5)
    for cmd in ['help dbgon', 'help sethosttrue', 'help script', 'help brklst', 'help wr', 'help rd']:
        print('#### ' + cmd)
        print(repr(mp._cmd(c, cmd, 1.5)))
finally:
    c.close()
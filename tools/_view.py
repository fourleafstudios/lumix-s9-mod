import sys, io, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.argv=['x']
import mlprores as mp
BS = chr(92)
c, port = mp._open_console('COM3')
try:
    mp._cmd(c, '', 0.5)
    print('### view head')
    print(repr(mp._cmd(c, 'view A:' + BS + 'S9_MENU.TXT', 3.0)[:600]))
finally:
    c.close()

import sys, io, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.argv=['x']
import mlprores as mp
c, port = mp._open_console('COM3')
try:
    mp._cmd(c, '', 0.5)
    for cmd in ['help wait', 'help echo', 'help view', 'help clear', 'help dbgprint']:
        print('#### ' + cmd)
        try:
            print(repr(mp._cmd(c, cmd, 1.5)))
        except Exception as e:
            print('ERR', e); break
finally:
    c.close()
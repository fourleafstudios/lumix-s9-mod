import sys, io, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.argv=['x']
import mlprores as mp
c, port = mp._open_console('COM3')
try:
    mp._cmd(c, '', 0.4)
    for ctrl in ['help eq', 'help ew', 'help ed', 'help db']:
        print('#### ' + ctrl)
        print(repr(mp._cmd(c, ctrl, 1.5)))
    t0 = time.time()
    for i in range(20):
        mp._cmd(c, 'eq 11e5b4000 %016x' % (0x1111000000000000 + i), 0.15)
    print('20 eq writes took %.2fs' % (time.time() - t0))
    print(repr(mp._cmd(c, 'dq 11e5b4000', 1.0)))
finally:
    c.close()
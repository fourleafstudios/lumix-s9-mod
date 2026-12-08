import sys, io, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.argv=['x']
import mlprores as mp
c, port = mp._open_console('COM3')
try:
    mp._cmd(c, '', 0.4)
    # 1) 确认 eq 的 addr 是 hex 不带 0x
    print('#### eq no-0x'); print(repr(mp._cmd(c, 'eq 11e5b4000 0123456789abcdef', 0.5)))
    print(repr(mp._cmd(c, 'dq 11e5b4000', 0.6)))
    # 2) 确认 eq 带 0x 前缀是否也work
    print('#### eq with-0x'); print(repr(mp._cmd(c, 'eq 0x11e5b4008 1111222233334444', 0.5)))
    print(repr(mp._cmd(c, 'dq 11e5b4000', 0.6)))
    # 3) 坏地址行为（未映射）
    print('#### eq bad addr'); print(repr(mp._cmd(c, 'eq 200000000 ffffffffffffffff', 0.8)))
    # 4) 非法参数
    print('#### eq junk'); print(repr(mp._cmd(c, 'eq zz yy', 0.8)))
finally:
    c.close()
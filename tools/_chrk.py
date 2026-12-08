import sys, io, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.argv=['x']
import mlprores as mp
import struct
c, port = mp._open_console('COM3')
sites = [(0x11cb58024,0x52800000),(0x11d37ba24,0x52800023),(0x11d384e94,0xd503201f),(0x11d3dff74,0xb933001f)]
try:
    mp._cmd(c, '', 0.5)
    for va, want in sites:
        raw = mp._dq_bytes(c, va & ~7, 16)
        off = va - (va & ~7)
        got = struct.unpack_from('<I', raw, off)[0]
        print('0x%09x = 0x%08x  want 0x%08x  %s' % (va, got, want, 'OK' if got==want else 'MISMATCH'))
finally:
    c.close()

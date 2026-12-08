
import os, sys, struct
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import mlmode_s9 as base
_a, p06, _b, _c = base._load_bins()
b = bytes(p06); B = base.P06_BASE; n = len(b)
def u32o(off): return struct.unpack_from('<I', b, off)[0]
a = 0x11D55E2E0
lo = a - 0x1100000000
print('looking for lo=0x%X' % lo)
print('u32 at 0x%X = 0x%X' % (a, u32o(a - B)))
# 已确认 0x11D6250A0 处 = lo
off = 0x11D6250A0 - B
print('verify', hex(u32o(off)), hex(u32o(off+4)))

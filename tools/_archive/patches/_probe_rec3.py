
import os, sys, struct
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import mlmode_s9 as base
_a, p06, _b, _c = base._load_bins()
b = bytes(p06); B = base.P06_BASE
def u32(va): return struct.unpack_from('<I', b, va - B)[0]
target = 0x11D55E2E0
lo = target - 0x200
print('search window', hex(lo), hex(target + 0x200))
for va in range(lo, target + 0x200, 8):
    v = u32(va)
    if v != 0:
        print(hex(va), hex(v))

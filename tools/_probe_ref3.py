
import os, sys, struct
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import mlmode_s9 as base
_a, p06, _b, _c = base._load_bins()
b = bytes(p06); B = base.P06_BASE
def u32o(off): return struct.unpack_from('<I', b, off)[0]
lo = 0x1D55E2E0
cnt = 0
for off in range(0, len(b) - 8, 4):
    if u32o(off) == lo:
        cnt += 1
        print('lo-only hit @0x%X hi=0x%X' % (B + off, u32o(off + 4)))
        if cnt > 6: break
print('total lo-only', cnt)

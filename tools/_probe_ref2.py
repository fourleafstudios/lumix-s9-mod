
import os, sys, struct
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import mlmode_s9 as base
_a, p06, _b, _c = base._load_bins()
b = bytes(p06); B = base.P06_BASE
n = len(b)
def u32off(off): return struct.unpack_from('<I', b, off)[0]
print('P06_BASE=0x%X len=0x%X end=0x%X' % (B, n, B + n))
lo16 = 0x1D55E2E0
hits = []
for off in range(0, n - 8, 4):
    if u32off(off) == lo16 and u32off(off + 4) == 1:
        hits.append(B + off)
print('refs:', len(hits))
for h in hits[:8]:
    print(' ', hex(h))

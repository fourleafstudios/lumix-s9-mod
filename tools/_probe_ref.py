
import os, sys, struct
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import mlmode_s9 as base
_a, p06, _b, _c = base._load_bins()
b = bytes(p06); B = base.P06_BASE
def u32(va): return struct.unpack_from('<I', b, va - B)[0]
lo16 = 0x1D55E2E0
hits = []
for va in range(0, len(b) - 8, 4):
    if u32(va) == lo16 and u32(va + 4) == 1:
        hits.append(B + va)
print('refs to 0x%09X:' % 0x11D55E2E0, len(hits))
for h in hits[:10]:
    print(' ', hex(h), 'ctx', [hex(u32(h - 8 + 4*i)) for i in range(6)])

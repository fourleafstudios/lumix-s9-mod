
import os, sys, struct
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import mlmode_s9 as base
_a, p06, _b, _c = base._load_bins()
b = bytes(p06); B = base.P06_BASE
def u32o(off): return struct.unpack_from('<I', b, off)[0]
off = 0x11D6250A0 - B
print('rec+0  =0x%08X' % u32o(off))
print('rec+8  =0x%08X' % u32o(off + 8))
print('anchor bytes at 0x11D55E2E0:', b[0x11D55E2E0 - B: 0x11D55E2E0 - B + 16].hex())
print('B=0x%X' % B)

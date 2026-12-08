import os, sys, struct
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import mlmode_s9 as base
_a, p06, _b, p09 = base._load_bins()
b = bytes(p06); B = base.P06_BASE
def u32(va): return struct.unpack_from('<I', b, va - B)[0]
for lo,hi in ((0x11D620000,0x11D620400),):
    for va in range(lo, hi, 0x18):
        print(hex(va), [hex(u32(va+4*i)) for i in range(6)])
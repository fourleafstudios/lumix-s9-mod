
import os, sys, struct
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import mlmode_s9 as base
_a, p06, _b, _c = base._load_bins()
b = bytes(p06); B = base.P06_BASE; n = len(b)
def u32o(off): return struct.unpack_from('<I', b, off)[0]
def dump(va, cnt=8):
    off = va - B
    print(hex(va), [hex(u32o(off + 4*i)) for i in range(cnt)])
rec = 0x11d6250a0
base_off = rec - B
# 记录 0x18：desc_ptr(8) subA_ptr(8) subB_ptr(8)
print('record @0x%X' % rec)
dump(rec, 6)
print()
print('scan back 0x600 for group start / stride check:')
for va in range(rec - 0x30, rec + 0x60, 8):
    dump(va, 2)

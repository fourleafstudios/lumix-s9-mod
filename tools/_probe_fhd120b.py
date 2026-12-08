
import os, sys, struct
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import mlmode_s9 as base
_a, p06, _b, _c = base._load_bins()
b = bytes(p06); B = base.P06_BASE; n = len(b)
def u32o(off): return struct.unpack_from('<I', b, off)[0]
def u16(va): return struct.unpack_from('<H', b, va - B)[0]
VA = 0x100000000
anch = 0x11D5509C0
# 找它的记录，然后前后逐条打印 (desc, w,h,sl)
lo = anch & 0xFFFFFFFF
pos = None
for off in range(0, n-8, 4):
    if u32o(off) == lo and u32o(off+4) == 1:
        pos = off; break
print('rec off', hex(B+pos))
for k in range(-3, 4):
    o = pos + k*0x18
    d = u32o(o) + VA; hi = u32o(o+4)
    print(k, hex(d), 'hi=%d' % hi, 'w,h,sl=', u16(d+4), u16(d+8), u32o((d+0x3C)-B))

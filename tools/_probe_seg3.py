
import os, sys, struct, json
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import mlmode_s9 as base
_a, p06, _b, _c = base._load_bins()
b = bytes(p06); B = base.P06_BASE; n = len(b)
def u32o(off): return struct.unpack_from('<I', b, off)[0]
def u16o(va): return struct.unpack_from('<H', b, va - B)[0]
VA = 0x100000000
o = 0x11D624FF8 - B
segs, cur, prev = [], [], None
while o + 0x18 <= n:
    lo = u32o(o); hi = u32o(o + 4)
    if hi != 1 or not (0x1D500000 <= lo < 0x1D600000): break
    dva = lo + VA
    key = (u16o(dva + 4), u16o(dva + 8))
    if key != prev:
        if cur: segs.append((prev, cur))
        cur = []; prev = key
    cur.append(dva)
    o += 0x18
if cur: segs.append((prev, cur))
for key, mem in segs:
    if key == (1920,1080) and len(mem) <= 6:
        print('seg', key, 'n=', len(mem), [hex(d) for d in mem])
# FHD120 锚点 0x11D5509C0 在哪个 seg
for key, mem in segs:
    if 0x11D5509C0 in mem:
        print('FHD120 anchor in seg', key, 'n=', len(mem), [hex(d) for d in mem])

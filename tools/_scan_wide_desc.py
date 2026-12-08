import sys, os, struct
sys.path.insert(0,'tools'); sys.path.insert(0,'experimental_hfr_120p_untested/tools')
import mlmode_s9 as base
p06, p09 = None, None
_, p06, _, p09 = base._load_bins()
def u16(b,o): return struct.unpack_from('<H', b, o)[0]
def u32(b,o): return struct.unpack_from('<I', b, o)[0]
# scan H.264/HEVC DESC region for records with w=5952
lo, hi = 0x11D550000, 0x11D640000
hits=[]
va=lo
while va < hi-0x60:
    off = va - base.P06_BASE
    w = u32(p06, off+0x04) & 0xFFFF
    h = u32(p06, off+0x08) & 0xFFFF
    if w in (5952, 4608, 5888) and 720 <= h <= 4096:
        hits.append((va, w, h, u32(p06,off+0x0C), u32(p06,off+0x14), u32(p06,off+0x18), u32(p06,off+0x1C), u32(p06,off+0x20), u32(p06,off+0x24), u32(p06,off+0x2C), u32(p06,off+0x30)))
    va += 4
seen=set()
for x in hits:
    key=(x[1],x[2],x[3],x[6])
    if key in seen: continue
    seen.add(key)
    print('VA=0x%09X w=%d h=%d f0C=%d f14=%d f18=%d f1C=%d f20=%d f24=%d BR=%d/%d' % x)
print('total distinct', len(seen))


import os, sys, struct, json
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import mlmode_s9 as base
_a, p06, _b, _c = base._load_bins()
b = bytes(p06); B = base.P06_BASE; n = len(b)
def u32o(off): return struct.unpack_from('<I', b, off)[0]
def u16o(va): return struct.unpack_from('<H', b, va - B)[0]
VA = 0x100000000

# 分段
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

def suba_of(dva):
    # 找 d 的记录以拿 subA
    lo = dva & 0xFFFFFFFF
    for off in range(0, n - 8, 4):
        if u32o(off) == lo and u32o(off + 4) == 1:
            return u32o(off + 8) + VA, u32o(off + 16) + VA
    return None, None

TARGETS = {'UHD25':(3840,2160,0x11D55E2E0),'UHD50':(3840,2160,0x11D55FB40),
           'C4K25':(4096,2160,0x11D5634A0),'C4K50':(4096,2160,0x11D564040),
           'FHD100':(1920,1080,0x11D550AE0),'FHD120':(1920,1080,0x11D5509C0)}
out = {}
for nm,(w,h,anch) in TARGETS.items():
    hit = None
    for key, mem in segs:
        if key == (w,h) and anch in mem:
            hit = (key, mem); break
    if not hit:
        print(nm,'NO SEG for anchor'); continue
    key, mem = hit
    sa, sb = suba_of(anch)
    out[nm] = dict(w=w, h=h, suba=hex(sa), subb=hex(sb),
                   members=[hex(d) for d in mem])
    print(nm, 'w/h', key, 'n=', len(mem), 'suba', hex(sa), 'subb', hex(sb))
json.dump(out, open(os.path.join(ROOT,'data','_422_runs_probe.json'),'w'), indent=1)
print('ok')

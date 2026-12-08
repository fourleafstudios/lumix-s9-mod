# ============================================================
# [已归档 · 禁止重跑] DEV PATCH / PROBE SCRIPT
# ------------------------------------------------------------
# 本脚本是 _probe_run3.py 的开发期一次性脚本，其作用已于 2026-12-08 之前
# 合并进正式工具（tools/hfr120_exp_suite.py / tools/mls9txt.py /
# tools/mlmode_s9_422_exp.py / tools/mlmode_s9_lowfps_exp.py）。
#
# 现状：
#   - 目标文件已经是打过补丁后的版本；
#   - 再次运行本脚本会因 old_string 找不到而崩溃，
#     或在已修文件上重复插入，产生"看起来跑通了"的假成功。
#
# 如需回溯当时改了什么：用 git log/git show 看 tools/ 下的正式文件，
# 不要执行本脚本。仅作为历史记录保留，供考古与责任追溯。
# ============================================================

import os, sys, struct, json
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import mlmode_s9 as base
_a, p06, _b, _c = base._load_bins()
b = bytes(p06); B = base.P06_BASE; n = len(b)
def u32o(off): return struct.unpack_from('<I', b, off)[0]

def find_rec(desc_va):
    lo = desc_va & 0xFFFFFFFF
    for off in range(0, n - 8, 4):
        if u32o(off) == lo and u32o(off + 4) == 1:
            return B + off
    return None

ANCH = [('UHD25',0x11D55E2E0),('UHD50',0x11D55FB40),('C4K25',0x11D5634A0),
        ('C4K50',0x11D564040),('FHD100',0x11D550AE0),('FHD120',0x11D5509C0)]
out = {}
for nm, a in ANCH:
    r = find_rec(a)
    print(nm, hex(a), '-> rec', hex(r) if r else 'NONE')
    if not r: continue
    off = r - B
    sa_lo = u32o(off + 8); sa_hi = u32o(off + 12)
    s = off
    while s - 0x18 >= 0:
        p = s - 0x18
        if u32o(p + 4) != 1 or u32o(p + 12) != sa_hi or u32o(p + 8) != sa_lo: break
        if not (0x1D500000 <= u32o(p) < 0x1D600000): break
        s = p
    e = off
    while e + 0x18 + 16 <= n:
        p = e + 0x18
        if u32o(p + 4) != 1 or u32o(p + 12) != sa_hi or u32o(p + 8) != sa_lo: break
        if not (0x1D500000 <= u32o(p) < 0x1D600000): break
        e = p
    members = []
    o = s
    while o <= e:
        dva = 0x1100000000 + u32o(o)
        w = struct.unpack_from('<H', b, (dva + 4) - B)[0]
        h = struct.unpack_from('<H', b, (dva + 8) - B)[0]
        s0 = struct.unpack_from('<H', b, (dva + 0x40) - B)[0]
        s1 = struct.unpack_from('<H', b, (dva + 0x48) - B)[0]
        mbs = struct.unpack_from('<H', b, (dva + 0x4C) - B)[0]
        members.append(dict(va=hex(dva), w=w, h=h, s0=s0, s1=s1, mbs=mbs,
                            f0c=u32o((dva + 0x0C) - B), f20=u32o((dva + 0x20) - B),
                            sl=u32o((dva + 0x3C) - B),
                            suba=hex(0x1100000000 + u32o(o + 8)),
                            subb=hex(0x1100000000 + u32o(o + 16))))
        o += 0x18
    out[nm] = dict(start=hex(s + B), n=len(members), suba=members[0]['suba'], members=members)
    print('   start', hex(s + B), 'n=', len(members), 'w/h', members[0]['w'], members[0]['h'])
json.dump(out, open(os.path.join(ROOT, 'data', '_422_runs_probe.json'), 'w'), indent=1)
print('wrote')

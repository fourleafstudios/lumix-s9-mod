# ============================================================
# [已归档 · 禁止重跑] DEV PATCH / PROBE SCRIPT
# ------------------------------------------------------------
# 本脚本是 _probe_run.py 的开发期一次性脚本，其作用已于 2026-12-08 之前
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

import os, sys, struct
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import mlmode_s9 as base

ANCHORS = {
    'UHD25': 0x11D55E2E0, 'UHD50': 0x11D55FB40, 'C4K25': 0x11D5634A0,
    'C4K50': 0x11D564040, 'FHD100': 0x11D550AE0, 'FHD120': 0x11D5509C0,
}
_a, p06, _b, _c = base._load_bins()
b = bytes(p06); B = base.P06_BASE; n = len(b)
def u32o(off): return struct.unpack_from('<I', b, off)[0]

rec_of = {}
for off in range(0, n - 8, 4):
    lo = u32o(off); hi = u32o(off + 4)
    if hi == 1 and 0x1D500000 <= lo < 0x1D600000:
        rec_of.setdefault(0x1100000000 + lo, B + off)

for nm, a in ANCHORS.items():
    r = rec_of.get(a)
    print(nm, hex(a), '-> rec', hex(r) if r else 'NONE')

# 以锚点记录为起点，向后扫连续记录直到 subA 变化
print()
for nm, a in ANCHORS.items():
    r = rec_of.get(a)
    if not r: continue
    off = r - B
    sa = u32o(off + 8)
    end = off
    while True:
        nxt = end + 0x18
        if nxt + 0x18 > n: break
        if u32o(nxt + 4) != 1 or not (0x1D500000 <= u32o(nxt) < 0x1D600000): break
        if u32o(nxt + 12) != 1 or u32o(nxt + 8) != sa: break
        end = nxt
    got = []
    o = r - B
    while o <= end:
        got.append((hex(B + o), hex(0x1100000000 + u32o(o)), hex(0x1100000000 + u32o(o + 8)), hex(0x1100000000 + u32o(o + 16))))
        o += 0x18
    print(nm, 'run start', hex(r), 'records', (end - (r - B)) // 0x18 + 1)
    for g in got: print('   ', g)

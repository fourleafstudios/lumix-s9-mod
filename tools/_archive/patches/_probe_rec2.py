# ============================================================
# [已归档 · 禁止重跑] DEV PATCH / PROBE SCRIPT
# ------------------------------------------------------------
# 本脚本是 _probe_rec2.py 的开发期一次性脚本，其作用已于 2026-12-08 之前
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
b = bytes(p06); B = base.P06_BASE
def u32(va): return struct.unpack_from('<I', b, va - B)[0]

# 锚点 DESC -> 反查记录（DESC 指针低 32 位 == 0x1d5xxxxx）
ANCHORS = {
    'UHD25': 0x11D55E2E0, 'UHD50': 0x11D55FB40, 'C4K25': 0x11D5634A0,
    'C4K50': 0x11D564040, 'FHD100': 0x11D550AE0, 'FHD120': 0x11D5509C0,
}
# 全量记录扫描 0x11D620000..0x11D640000
recs = []
for va in range(0x11D620000, 0x11D640000, 0x18):
    d = u32(va); d += 0x1100000000 if False else 0
    # 记录的第一个指针低 32 位 0x1d5xxxxx，高 32 位 = 1 -> VA 0x11D5xxxxx
    hi = u32(va + 4)
    if d >= 0x1D500000 and d < 0x1D600000 and hi == 1:
        desc = 0x1100000000 + d
        sa = u32(va + 8) | (u32(va + 12) << 32) if False else 0x1100000000 + u32(va + 8)
        sb = 0x1100000000 + u32(va + 16)
        recs.append((va, desc, sa, sb))
print('records found:', len(recs))
by_desc = {d: (va, sa, sb) for va, d, sa, sb in recs}
for nm, a in ANCHORS.items():
    print(nm, hex(a), 'in-array' if a in by_desc else 'MISSING', by_desc.get(a))

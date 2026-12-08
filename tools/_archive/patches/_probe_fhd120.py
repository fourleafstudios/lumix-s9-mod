# ============================================================
# [已归档 · 禁止重跑] DEV PATCH / PROBE SCRIPT
# ------------------------------------------------------------
# 本脚本是 _probe_fhd120.py 的开发期一次性脚本，其作用已于 2026-12-08 之前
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
def u16o(va): return struct.unpack_from('<H', b, va - B)[0]
VA = 0x100000000
def fields(dva):
    return dict(w=u16o(dva+4), h=u16o(dva+8), s0=u16o(dva+0x40), s1=u16o(dva+0x48),
                mbs=u16o(dva+0x4C), f0c=u32o((dva+0x0C)-B), f20=u32o((dva+0x20)-B),
                sl=u32o((dva+0x3C)-B), stride=u32o((dva+0x44)-B))
for d in (0x11D550C00, 0x11D5509C0, 0x11D554B00, 0x11D554980):
    print(hex(d), fields(d))
print()
# 0x11D5509C0 的记录位置与 subA
lo = 0x11D5509C0
for off in range(0, n-8, 4):
    if u32o(off) == lo and u32o(off+4) == 1:
        print('rec @0x%X suba=0x%X subb=0x%X' % (B+off, u32o(off+8)+VA, u32o(off+16)+VA))

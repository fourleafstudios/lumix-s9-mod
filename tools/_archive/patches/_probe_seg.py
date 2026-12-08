# ============================================================
# [已归档 · 禁止重跑] DEV PATCH / PROBE SCRIPT
# ------------------------------------------------------------
# 本脚本是 _probe_seg.py 的开发期一次性脚本，其作用已于 2026-12-08 之前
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
_a, p06, _b, _c = base._load_bins()
b = bytes(p06); B = base.P06_BASE; n = len(b)
def u32o(off): return struct.unpack_from('<I', b, off)[0]
def u16o(va): return struct.unpack_from('<H', b, va - B)[0]
VA = 0x100000000
# 从 0x11D624FF8 开始按 (desc 的 w,h) 分段
o = 0x11D624FF8 - B
prev = None
seg = []
segs = []
while o + 0x18 <= n:
    lo = u32o(o); hi = u32o(o + 4)
    if hi != 1 or not (0x1D500000 <= lo < 0x1D600000): break
    dva = lo + VA
    key = (u16o(dva + 4), u16o(dva + 8))
    if key != prev:
        if seg: segs.append(seg)
        seg = []
        prev = key
    seg.append((hex(dva), key))
    o += 0x18
if seg: segs.append(seg)
for s in segs:
    print('seg w/h', s[0][1], 'n=', len(s), 'first', s[0][0], 'last', s[-1][0])

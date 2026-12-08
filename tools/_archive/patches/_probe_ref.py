# ============================================================
# [已归档 · 禁止重跑] DEV PATCH / PROBE SCRIPT
# ------------------------------------------------------------
# 本脚本是 _probe_ref.py 的开发期一次性脚本，其作用已于 2026-12-08 之前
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
b = bytes(p06); B = base.P06_BASE
def u32(va): return struct.unpack_from('<I', b, va - B)[0]
lo16 = 0x1D55E2E0
hits = []
for va in range(0, len(b) - 8, 4):
    if u32(va) == lo16 and u32(va + 4) == 1:
        hits.append(B + va)
print('refs to 0x%09X:' % 0x11D55E2E0, len(hits))
for h in hits[:10]:
    print(' ', hex(h), 'ctx', [hex(u32(h - 8 + 4*i)) for i in range(6)])

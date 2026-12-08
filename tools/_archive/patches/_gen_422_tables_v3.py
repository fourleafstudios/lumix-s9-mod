# ============================================================
# [已归档 · 禁止重跑] DEV PATCH / PROBE SCRIPT
# ------------------------------------------------------------
# 本脚本是 _gen_422_tables_v3.py 的开发期一次性脚本，其作用已于 2026-12-08 之前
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
import mlmode_s9 as base  # noqa: E402

# 6 个菜单槽 run：(run 名, 槽宽, 槽高, 锚点 DESC, subA 缓冲表)
SLOTS = [
    ('UHD25',  3840, 2160, 0x11D55E2E0, 0x11D54B7F0),
    ('UHD50',  3840, 2160, 0x11D55FB40, 0x11D54B7F0),
    ('C4K25',  4096, 2160, 0x11D5634A0, 0x11D54B7F0),
    ('C4K50',  4096, 2160, 0x11D564040, 0x11D54B7F0),
    ('FHD100', 1920, 1080, 0x11D550AE0, 0x11D54B7F0),
    ('FHD120', 1920, 1080, 0x11D5509C0, 0x11D54C3A0),
]
REC_STEP = 0x18


def main():
    _p06, p06, _p09, _p09 = base._load_bins()
    b = bytearray(p06)
    def u32(va):
        return struct.unpack_from('<I', b, va - base.P06_BASE)[0]
    for run, w, h, anchor, suba in SLOTS:
        print('RUN', run, hex(anchor), 'subA', hex(suba))
        # 记录数组：从 DESC 指针本身出发找它所在的 0x18 记录
        print('  anchor u32[0]=0x%08X u32[4]=0x%08X u32[8]=0x%08X'
              % (u32(anchor), u32(anchor + 4), u32(anchor + 8)))


if __name__ == '__main__':
    main()

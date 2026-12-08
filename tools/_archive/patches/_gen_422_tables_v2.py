# ============================================================
# [已归档 · 禁止重跑] DEV PATCH / PROBE SCRIPT
# ------------------------------------------------------------
# 本脚本是 _gen_422_tables_v2.py 的开发期一次性脚本，其作用已于 2026-12-08 之前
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
# -*- coding: utf-8 -*-
"""Regenerate tools/_422_tables.py from P06 firmware dump.

Usage:
  PYTHONIOENCODING=utf-8 python -X utf8 tools/_gen_422_tables.py > tools/_422_tables.py
"""
import os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import mlmode_s9 as base  # noqa: E402

SLOTS = [
    ('UHD25', 3840, 2160, 0x11D54B7F0, [
        (0x11D55E2E0, 1, 19, 15, 150, 34, 0, 4080),
    ]),
]
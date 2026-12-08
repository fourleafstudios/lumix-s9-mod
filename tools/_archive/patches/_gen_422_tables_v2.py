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
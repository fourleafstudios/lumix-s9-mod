#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""_photo_usages.py — 读 shell 里 menu-equivalent 设置命令的用法(只读, 主线程)."""
import sys, os
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE)
import mlprores as mp
c,p=mp._open_console("COM3")
try:
    for _ in range(2): mp._cmd(c,"",0.4)
    assert "DC-S9" in mp._cmd(c,"version",0.8)
    for cmd in ["rec_mode_ctrl","sfwmode","rec_sh_burst","isp","smu"]:
        mp._cmd(c,"",0.3)
        out=mp._cmd(c,cmd,1.0)
        print(f"===== {cmd} =====\n{out[:600]}\n")
finally:
    try: c.close()
    except Exception as e: print("close",e)

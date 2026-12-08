#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""_photo_link_check.py — 极小串口体检：列端口 + 有界 version 读，任何异常都捕获."""
import sys, os
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import time
try:
    import mlconsole
    ports = mlconsole.list_ports()
    print("ports:", ports)
except Exception as e:
    print("list_ports error:", e)
try:
    import mlprores as mp
    c, p = mp._open_console("COM3")
    try:
        mp._cmd(c, "", 0.3)
        v = mp._cmd(c, "version", 0.8)
        print("version on", p, "=>", repr(v[:200]))
    finally:
        try: c.close()
        except Exception as e: print("close err:", e)
except Exception as e:
    print("open/cmd error:", type(e).__name__, e)

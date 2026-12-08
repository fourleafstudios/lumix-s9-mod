#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""_photo_probe_live3.py — 读当前模式 + 控制组 rec_test 2(normal_still). 真实拍摄一次,低风险."""
import sys, os
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import mlprores as mp
PORT = sys.argv[1] if len(sys.argv) > 1 else "COM3"
c, port = mp._open_console(PORT)
def run(cmd, wait):
    r = mp._cmd(c, cmd, wait)
    print("\n$ %s\n%s" % (cmd, r[:1200]))
try:
    mp._cmd(c, "", 0.4)
    assert "DC-S9" in mp._cmd(c, "version", 0.8)
    run("sfwmode", 1.2)
    run("sfwinfo", 1.0)
    print("\n===== 控制组: rec_test 2 (normal_still) =====")
    run("rec_test 2", 3.0)
finally:
    try: c.close()
    except Exception: pass

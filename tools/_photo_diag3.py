#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""_photo_diag3.py — 复刻 probe4 的干净发送路径 (无前置 drain/计数), 看 rec_test 8 是否正常."""
import sys, os, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import mlprores as mp
c, p = mp._open_console("COM3")
def drain(secs, qb=0.8):
    t0=time.time(); out=b""
    while time.time()-t0<secs:
        ch=c.read(timeout=0.2, idle=0.1)
        if ch: out+=ch
        elif out and time.time()-t0>qb: break
    return out.decode("utf-8","replace")
try:
    # 强同步：连发两次空行读到干净提示符
    for _ in range(2):
        mp._cmd(c,"",0.4)
    assert "DC-S9" in mp._cmd(c,"version",0.8)
    mp._cmd(c,"",0.4)  # 拿到干净 >
    print("=== send rec_test 8 (ret echo) ===")
    ret = mp._cmd(c,"rec_test 8",1.2)
    print("RET:", repr(ret[:200]))
    print("=== async ===")
    print(drain(9.0)[:1200] or "(none)")
finally:
    try: c.close()
    except Exception as e: print("close", e)

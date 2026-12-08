#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""_photo_diag.py — 只读诊断: dbgprint 尾巴 + rec_test 用法 + 试 normal_still(2) 判线程是否全卡."""
import sys, os, time, re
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
    mp._cmd(c,"",0.3); assert "DC-S9" in mp._cmd(c,"version",0.8)
    print("=== rec_test (usage, 主线程) ===")
    mp._cmd(c,"rec_test",0.8); print(drain(1.2)[:300])
    print("\n=== dbgprint (尾巴) ===")
    try:
        mp._cmd(c,"dbgprint",1.5); print(drain(2.5)[-900:])
    except Exception as e:
        print("dbgprint err", e)
    print("\n=== 试 rec_test 2 (normal_still) 判线程 ===")
    try:
        mp._cmd(c,"rec_test 2",0.8)
    except Exception as e:
        print("send err", e)
    log = drain(6.0)
    print(log[:900] if log.strip() else "(无回显 → REC_TEST 线程全局卡住)")
finally:
    try: c.close()
    except Exception as e: print("close", e)

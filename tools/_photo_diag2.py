#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""_photo_diag2.py — 修正: 抓 _cmd 返回值 + 异步 drain."""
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
    mp._cmd(c,"",0.3); assert "DC-S9" in mp._cmd(c,"version",0.8)
    print("=== rec_test usage (return) ===")
    print(mp._cmd(c,"rec_test",1.0)[:700])
    print("\n=== dbgprint (return) ===")
    print(mp._cmd(c,"dbgprint",1.5)[:900])
    print("\n=== rec_test 2 normal_still: return + async ===")
    ret = mp._cmd(c,"rec_test 2",1.0)
    print("RET:", ret[:300])
    print("ASYNC:", drain(6.0)[:900] or "(none)")
finally:
    try: c.close()
    except Exception as e: print("close", e)

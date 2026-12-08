#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""_photo_probe_live5.py — 确认落盘 + 试 lighten blend(Live Composite 引擎). 只读+工厂拍摄."""
import sys, os, time, re
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import mlprores as mp
PORT = sys.argv[1] if len(sys.argv) > 1 else "COM3"
c, port = mp._open_console(PORT)
def drain(secs):
    t0=time.time(); out=b""
    while time.time()-t0<secs:
        ch=c.read(timeout=0.2, idle=0.1)
        if ch: out+=ch
        elif out and time.time()-t0>1.0: break
    return out.decode("utf-8","replace")
def pc():
    r=mp._cmd(c,"sfwinfo",0.9); m=re.search(r"ProcCount=(\d+)",r); j=re.search(r"JpegRecProcCount=(\d+)",r)
    return "Proc=%s Jpeg=%s"%(m.group(1) if m else "?", j.group(1) if j else "?")
try:
    mp._cmd(c,"",0.4); assert "DC-S9" in mp._cmd(c,"version",0.8)
    print("$ ls"); print(drain(1.2)[:1200])
    print("\n========== rec_test 19 1 : lighten blend IPU (Live Composite) ==========")
    print(mp._cmd(c,"rec_test 19 1",1.0)[:300])
    print(drain(9.0)[:1600])
    print("after blend:", pc())
    print("\n$ ls"); print(drain(1.5)[:1500])
finally:
    try: c.close()
    except Exception: pass

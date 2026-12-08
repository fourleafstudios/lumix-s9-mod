#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""_photo_one.py — 单发一个测试, 同连接立即读 sfwinfo(容错), 打印完整异步日志."""
import sys, os, time, re
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE)
import mlprores as mp
KEYS=["ProcCount","JpegRecProcCount","RawRecProcCount","AllocatedStorageMediaCount","UsedRecInfoIndexCount"]
def rd(c,secs):
    t0=time.time(); out=""
    while time.time()-t0<secs:
        ch=c.read(timeout=0.25,idle=0.1)
        if ch: out+=ch.decode("utf-8","replace")
        elif out and time.time()-t0>1.0 and secs>3: pass
    return out
CMD=sys.argv[1] if len(sys.argv)>1 else "rec_test 8"
WAIT=int(sys.argv[2]) if len(sys.argv)>2 else 15
c,p=mp._open_console("COM3")
try:
    for _ in range(2): mp._cmd(c,"",0.45)
    assert "DC-S9" in mp._cmd(c,"version",0.9)
    pre=mp._cmd(c,"sfwinfo",1.4)
    print("PRE:", {k:(re.search(k+r"=(\d+)",pre) or [None,"?"])[1] for k in KEYS})
    mp._cmd(c,"",0.45)
    print(f">>> {CMD}")
    ret=mp._cmd(c,CMD,1.2); print("RET:",repr(ret[:160]))
    log=rd(c,WAIT); print("LOG:", log[:1600] if log.strip() else "(none)")
    try:
        mp._cmd(c,"",0.5)
        post=mp._cmd(c,"sfwinfo",1.4)
        print("POST:", {k:(re.search(k+r"=(\d+)",post) or [None,"?"])[1] for k in KEYS})
    except Exception as e:
        print("POST read failed (link likely re-enumerated):", type(e).__name__, e)
finally:
    try: c.close()
    except: pass

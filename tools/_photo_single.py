#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""_photo_single.py — 单发单测 patient 模式: 先 raw sfwinfo 看状态, 再跑一个测试(默认 normal_still), 逐行打印直到 [end]/超时."""
import sys, os, time, re
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE)
import mlprores as mp
KEYS=["ProcCount","JpegRecProcCount","RawRecProcCount","AllocatedStorageMediaCount"]

def read_until(c, timeout, endmark=None):
    t0=time.time(); out=""
    last=time.time()
    while time.time()-t0<timeout:
        ch=c.read(timeout=0.25, idle=0.08)
        if ch:
            s=ch.decode("utf-8","replace"); out+=s; last=time.time()
        else:
            if endmark and endmark in out: break
            if out and time.time()-last>2.5: break
    return out

def counts(out):
    d={}
    for k in KEYS:
        m=re.search(k+r"\s*[:=]\s*(\d+)", out)
        if m: d[k]=int(m.group(1))
    return d

c,p=mp._open_console("COM3")
try:
    for _ in range(2): mp._cmd(c,"",0.45)
    print("version ok:", "DC-S9" in mp._cmd(c,"version",0.9))
    raw=mp._cmd(c,"sfwinfo",1.5)+read_until(c,2.0)
    print("=== raw sfwinfo ===")
    print(raw[:1200])
    print("=== counts(pre) ===", counts(raw))
    mp._cmd(c,"",0.45)
    CMD=sys.argv[1] if len(sys.argv)>1 else "rec_test 2"
    print(f"\n>>> send {CMD}")
    ret=mp._cmd(c,CMD,1.2)
    print("RET:",repr(ret[:200]))
    log=read_until(c,25,endmark="[end]")
    print("=== async log ===")
    print(log[:1600] if log.strip() else "(none)")
    mp._cmd(c,"",0.45)
    raw2=mp._cmd(c,"sfwinfo",1.5)+read_until(c,2.0)
    print("=== counts(post) ===", counts(raw2))
finally:
    try: c.close()
    except Exception as e: print("close",e)

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""_photo_runA.py — 服务模式 A 方案: rec_test 依次跑 HRS(三脚架/手持)/HDR/多曝, 干净同步+计数核验."""
import sys, os, time, re
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE)
import mlprores as mp
KEYS=["ProcCount","JpegRecProcCount","RawRecProcCount","AllocatedStorageMediaCount"]

def drain(c,secs,qb=1.0):
    t0=time.time(); out=b""
    while time.time()-t0<secs:
        ch=c.read(timeout=0.25, idle=0.1)
        if ch: out+=ch
        elif out and time.time()-t0>qb: break
    return out.decode("utf-8","replace")

def sfwinfo(c):
    out=mp._cmd(c,"sfwinfo",1.4) + drain(c,1.2)
    d={}
    for k in KEYS:
        m=re.search(k+r"\s*[:=]\s*(\d+)", out)
        if m: d[k]=int(m.group(1))
    return d

def sync(c):
    for _ in range(2): mp._cmd(c,"",0.45)

def one(c, cmd, wait_s):
    sync(c); b=sfwinfo(c); sync(c)
    ret=mp._cmd(c, cmd, 1.3)
    if "invalid command" in ret:
        sync(c); ret=mp._cmd(c, cmd, 1.3)
    log=drain(c, wait_s)
    sync(c); a=sfwinfo(c)
    return ret, log, b, a

c,p=mp._open_console("COM3")
TESTS=[("HRS 三脚架","rec_test 15 0",28),("HRS 手持","rec_test 15 1",28),
       ("HDR Still","rec_test 8",14),("多重曝光","rec_test 3",14)]
try:
    sync(c); assert "DC-S9" in mp._cmd(c,"version",0.9)
    for name,cmd,w in TESTS:
        print("\n"+"="*60+f"\n### {name}  <{cmd}>\n"+"="*60)
        ret,log,b,a=one(c,cmd,w)
        print("RET:",repr(ret[:160]))
        print("BEFORE:",b)
        print("LOG:")
        print(log[:1400] if log.strip() else "(无异步回显)")
        print("AFTER:",a)
        print("=> Jpeg delta:", a.get("JpegRecProcCount",0)-b.get("JpegRecProcCount",0),
              "Raw delta:", a.get("RawRecProcCount",0)-b.get("RawRecProcCount",0),
              "Proc delta:", a.get("ProcCount",0)-b.get("ProcCount",0))
finally:
    try: c.close()
    except Exception as e: print("close",e)

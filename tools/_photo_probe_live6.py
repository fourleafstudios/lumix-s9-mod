#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""_photo_probe_live6.py — 找落盘路径 + hdr_still 记录进程时间线."""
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
        elif out and time.time()-t0>0.8: break
    return out.decode("utf-8","replace")
def counts():
    r=mp._cmd(c,"sfwinfo",0.8)
    d={}
    for k in ["ProcCount","JpegRecProcCount","RawRecProcCount","AllocatedStorageMediaCount"]:
        m=re.search(k+r"=(\d+)",r); d[k]=m.group(1) if m else "?"
    return d
try:
    mp._cmd(c,"",0.4); assert "DC-S9" in mp._cmd(c,"version",0.8)
    print("=== ls 路径探测 ===")
    for p in ["/","/mnt","/media","/DCIM","/sd","/sdcard","/storage","/mnt/sd"]:
        mp._cmd(c,"ls "+p,0.6); print("  ls %-9s -> %r"%(p, drain(0.7)[:160].replace(chr(10)," ")))
    print("\n=== hdr_still 记录进程时间线 ===")
    print("t0", counts())
    mp._cmd(c,"rec_test 8",0.8)
    for i in range(8):
        time.sleep(1.2)
        print("t+%ds"%((i+1)), counts())
    print("\n尾部日志:", drain(2.0)[-500:])
finally:
    try: c.close()
    except Exception: pass

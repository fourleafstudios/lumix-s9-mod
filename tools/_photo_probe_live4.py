#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""_photo_probe_live4.py — 实跑 rec_test 8(hdr_still) / 3(multi_expo),抓管线日志.
在用户自有 DC-S9 调试 shell 上执行工厂自检拍摄(写卡,非刷写固件)。"""
import sys, os, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import mlprores as mp
PORT = sys.argv[1] if len(sys.argv) > 1 else "COM3"
c, port = mp._open_console(PORT)

def drain(secs):
    t0 = time.time(); out = b""
    while time.time() - t0 < secs:
        ch = c.read(timeout=0.2, idle=0.1)
        if ch: out += ch
        else:
            if out and time.time() - t0 > 1.0: break
    return out.decode("utf-8", "replace")

def send(cmd, wait=1.0):
    print("\n$ %s" % cmd)
    print(mp._cmd(c, cmd, wait)[:400])

def proccount():
    r = mp._cmd(c, "sfwinfo", 0.9)
    import re
    m = re.search(r"ProcCount=(\d+)", r)
    jp = re.search(r"JpegRecProcCount=(\d+)", r)
    rw = re.search(r"RawRecProcCount=(\d+)", r)
    return "ProcCount=%s Jpeg=%s Raw=%s" % (m.group(1) if m else "?", jp.group(1) if jp else "?", rw.group(1) if rw else "?")

try:
    mp._cmd(c, "", 0.4)
    assert "DC-S9" in mp._cmd(c, "version", 0.8)
    print("normal_still 收尾:", proccount())
    # ---- HDR Still (T1) ----
    print("\n========== rec_test 8 : hdr_still ==========")
    send("rec_test 8", 1.0)
    print(drain(8.0)[:1600])
    print("after hdr_still:", proccount())
    # ---- multi_expo (T1) ----
    print("\n========== rec_test 3 : multi_expo ==========")
    send("rec_test 3", 1.0)
    print(drain(8.0)[:1600])
    print("after multi_expo:", proccount())
finally:
    try: c.close()
    except Exception: pass

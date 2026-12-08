#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""_photo_probe_live2.py — 修正对齐后复核 + shell 只读命令发现(rec_test 等). 只读."""
import sys, os, struct
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import mlprores as mp
import mlphoto_scan as scan
PORT = sys.argv[1] if len(sys.argv) > 1 else "COM3"
p06 = scan._load()[1]

def aligned_read(c, va, n):
    base = va & ~0xF
    skip = va - base
    total = skip + n
    buf = bytearray()
    off = 0
    while off < total:
        buf += mp._dq_bytes(c, base + off, 16); off += 16
    return bytes(buf[skip:skip+n])

c, port = mp._open_console(PORT)
try:
    mp._cmd(c, "", 0.4)
    ver = mp._cmd(c, "version", 0.8)
    assert "DC-S9" in ver and "0210" in ver
    print("=== 对齐复核 (此前 MISMATCH/READ-FAIL 的符号) ===")
    for name, va, part, sub in scan.PHOTO_SYMBOLS:
        if part != "p06": continue
        if name in ("usage_normal_still","usage_white_set","usage_power_zoom","usage_hdr_still",
                    "hdrexpose_M_HDR_AUTO","cmd_4kphoto_marking","IM_HDR_Init_a"):
            n = len(sub.encode()) + 6
            live = aligned_read(c, va, n)
            st = p06[va - scan.P06_BASE: va - scan.P06_BASE + n]
            print("  %-22s 0x%09X live=%r  bytesEqStatic=%s containsSubstr=%s" % (
                name, va, live.decode("latin-1","replace"), st == live, sub.encode() in live))
    print("\n=== shell 只读命令发现 ===")
    for cmd in ["rec_test", "rec_sh_burst", "rec_mode_ctrl", "sfwinfo"]:
        resp = mp._cmd(c, cmd, 1.2)
        print("\n$ %s\n%s" % (cmd, resp[:800]))
finally:
    try: c.close()
    except Exception: pass

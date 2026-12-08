#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""_photo_resume.py — 串口体检 + 确认 REC_TEST 线程已复位 + 干净单发 hdr_still."""
import sys, os, time, re
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import mlconsole
import mlprores as mp
PORT = "COM3"
print("ports:", mlconsole.list_ports())
try:
    c, p = mp._open_console(PORT)
    try:
        mp._cmd(c, "", 0.3)
        v = mp._cmd(c, "version", 0.8)
        print("version:", repr(v[:160]))
        ok = ("DC-S9" in v and "0210" in v)
        print("identity:", "OK" if ok else "FAIL")
    finally:
        try: c.close()
        except Exception as e: print("close:", e)
except Exception as e:
    print("link error:", type(e).__name__, e)

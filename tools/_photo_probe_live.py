#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""_photo_probe_live.py — Track F 真机只读握手 + 静态↔活体地址一致性核验.
只读 (dq/version)，绝不写入。目的：证明本机运行固件与我们静态定位的地址逐一对应，
为后续 Route1/Route2 解锁提供 preflight 基线。
用法: python -X utf8 tools/_photo_probe_live.py [COM3]
"""
import sys, os, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mlprores as mp
import mlphoto_scan as scan

PORT = sys.argv[1] if len(sys.argv) > 1 else "COM3"
p05, p06, p09 = scan._load()

def static_bytes(va, n):
    blob = {"p05": p05, "p06": p06, "p09": p09}
    base = {"p05": scan.P05_BASE, "p06": scan.P06_BASE, "p09": scan.P09_BASE}
    if scan.P05_BASE <= va < scan.P05_BASE + len(p05): return p05[va - scan.P05_BASE: va - scan.P05_BASE + n]
    if scan.P06_BASE <= va < scan.P06_BASE + len(p06): return p06[va - scan.P06_BASE: va - scan.P06_BASE + n]
    if scan.P09_BASE <= va < scan.P09_BASE + len(p09): return p09[va - scan.P09_BASE: va - scan.P09_BASE + n]
    raise ValueError("VA out of range: 0x%x" % va)

c, port = mp._open_console(PORT)
print("opened", port)
try:
    mp._cmd(c, "", 0.4)
    ver = mp._cmd(c, "version", 1.0)
    print("VERSION:", repr(ver))
    if "DC-S9" not in ver or "0210" not in ver:
        print("!! camera identity check FAILED (need DC-S9 / 0210)")
        sys.exit(2)
    print("identity OK (DC-S9 / 0210)\n")

    ok = 0; bad = []
    print("=== 静态 vs 活体 地址一致性 (%d 符号) ===" % len(scan.PHOTO_SYMBOLS))
    for name, va, part, sub in scan.PHOTO_SYMBOLS:
        n = 16 if len(sub) <= 16 else 32
        want = sub.encode("latin-1", "replace")
        try:
            live = mp._dq_bytes(c, va, n)
        except Exception as e:
            bad.append((name, va, "READ-FAIL %s" % e)); continue
        got = live.find(want)
        st = static_bytes(va, n)
        same = (st[:n] == live)
        mark = "PASS" if (got >= 0 and same) else ("SUBSTR-ONLY" if got >= 0 else "MISMATCH")
        if got >= 0 and same: ok += 1
        else: bad.append((name, va, mark))
        print("  %-22s 0x%09X  live=%-13s bytesEqStatic=%s" % (name, va, mark, same))
    print("\n一致: %d/%d" % (ok, len(scan.PHOTO_SYMBOLS)))
    for b in bad: print("  ! ", b)

    # 菜单表头活体核验
    mt = scan.STOCK_MENU_TABLE_VA
    live_mt = mp._dq_bytes(c, mt, 32)
    st_mt = static_bytes(mt, 32)
    print("\n=== 主菜单表 0x%X 首32B ===" % mt)
    print("  static:", st_mt.hex())
    print("  live  :", live_mt.hex())
    print("  bytesEqStatic =", st_mt == live_mt)

    # 只读探索 shell 能力
    print("\n=== shell 只读探测 ===")
    for cmd in ["help"]:
        print("  $ %s ->\n%s" % (cmd, mp._cmd(c, cmd, 1.0)[:600]))
finally:
    try: c.close()
    except Exception: pass

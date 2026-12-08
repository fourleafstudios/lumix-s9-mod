#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""s9stock.py - global "is the camera clean?" scan / restore.

Every patch engine in this repo writes a known set of qwords. This tool builds the
UNION of all of them, reads those qwords live over the service shell, and compares
them against the firmware dump. That answers the one question that blocks an
experiment: is there leftover state from an earlier mode that was never restored?

  scan   read-only report; lists every address whose live value != stock
  fix    writes the stock value back for every drifted address, then re-scans
  list   show the address universe per source without touching the camera

Sources unioned: mlmode_s9.MODES, mlmode_s9_hfr_exp.MODES,
mlmode_s9_422_exp.EXPERIMENTAL_MODES, mlmode_s9_lowfps_exp.MODES, and the
s9direct feature packs (daily / menu / nr0 / gates).

Usage
    python -X utf8 tools/s9stock.py scan [--port COM3]
    python -X utf8 tools/s9stock.py fix  [--port COM3] [--yes]
    python -X utf8 tools/s9stock.py list
"""
from __future__ import annotations

import argparse
import os
import struct
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "experimental_hfr_120p_untested", "tools"))

import mlmode_s9 as base          # noqa: E402
import mlprores as mp             # noqa: E402

P05_BASE = 0x10F925E00
P05_LEN = 0x1125E5DFF - P05_BASE + 1


def _p05_bytes():
    try:
        import fw_locate as fwl
        p = str(fwl.require_partition("p05"))
        with open(p, "rb") as f:
            return f.read()
    except Exception:
        return None


def stock_of(qva, p05):
    # The 4 KiB scratch carve-out (SCR_CTU_BASE..+0x1000) reads back as erased
    # 0xFF on a cold boot, not as zero. base._read_stock_qword's "0 baseline" is a
    # compile-time convenience, not a hardware fact, so a plain scan flags every
    # scratch qword as drift. Treat erased 0xFF..FF as the clean state here; a real
    # leftover patch shows up as a non-0xFF value.
    if base.SCR_CTU_BASE <= qva < base.SCR_CTU_BASE + 0x1000:
        return 0xFFFFFFFFFFFFFFFF
    try:
        return base._read_stock_qword(base._P06_CACHE[0], base._P06_CACHE[1], qva)
    except Exception:
        pass
    if p05 is not None and P05_BASE <= qva <= P05_BASE + len(p05) - 8:
        return struct.unpack_from("<Q", p05, qva - P05_BASE)[0]
    return None


def collect():
    """-> {source: {qva: stock_qword_or_None}} plus a flat union."""
    _, p06, _, p09 = base._load_bins()
    base._P06_CACHE = (p06, p09)
    p05 = _p05_bytes()

    src = {}
    engines = [("base", base, "MODES")]
    try:
        import mlmode_s9_hfr_exp as e
        engines.append(("hfr_exp", e, "MODES"))
    except Exception as ex:
        print("  [warn] hfr_exp unavailable: %s" % ex)
    try:
        import mlmode_s9_422_exp as x
        engines.append(("x422", x, "EXPERIMENTAL_MODES"))
    except Exception as ex:
        print("  [warn] x422 unavailable: %s" % ex)
    try:
        import mlmode_s9_lowfps_exp as lo
        engines.append(("lowfps", lo, "MODES"))
    except Exception as ex:
        print("  [warn] lowfps unavailable: %s" % ex)

    for tag, mod, attr in engines:
        table = getattr(mod, attr, {})
        for name, info in table.items():
            try:
                ops = info["build"](False)
                comp = getattr(mod, "_compile_qwords", None) or base._compile_qwords
                qs = comp(ops, p06, p09)
            except Exception as ex:
                print("  [warn] %s/%s build failed: %s" % (tag, name, ex))
                continue
            for qva, _stk, _pat, is_scr in qs:
                src.setdefault(tag, {}).setdefault(qva, stock_of(qva, p05))

    # feature packs from s9direct
    try:
        import s9direct as sd
        for pack in ("daily", "menu", "nr0", "gates"):
            try:
                _lines, ops = sd.build_pack(pack)
            except Exception:
                continue
            for op in ops:
                src.setdefault("pack:" + pack, {}).setdefault(op.va & ~7, None)
    except Exception as ex:
        print("  [warn] s9direct packs unavailable: %s" % ex)

    union = {}
    for tag, d in src.items():
        for qva, stk in d.items():
            if qva not in union:
                union[qva] = stock_of(qva, p05)
    return src, union


def _open(port):
    c, p = mp._open_console(port)
    mp._cmd(c, "", 0.4)
    return c, p


def _read_many(c, addrs):
    got = {}
    order = sorted(addrs)
    runs = []
    for a in order:
        if runs and a == runs[-1][1] + 8:
            runs[-1] = (runs[-1][0], a)
        else:
            runs.append((a, a))
    for lo, hi in runs:
        n = hi - lo + 8
        raw = mp._dq_bytes(c, lo, n)
        for off in range(0, n, 8):
            got[lo + off] = struct.unpack_from("<Q", raw, off)[0]
    return got


def cmd_list(_a):
    src, union = collect()
    print("=== address universe per source ===")
    for tag in sorted(src):
        known = sum(1 for v in src[tag].values() if v is not None)
        print("  %-14s %4d qwords (%d stock-known)" % (tag, len(src[tag]), known))
    print("  %-14s %4d qwords (union)" % ("TOTAL", len(union)))
    return 0


def cmd_scan(a):
    src, union = collect()
    addrs = [q for q in union if union[q] is not None]
    unknown = [q for q in union if union[q] is None]
    print("scan: %d qwords (%d unknown-range skipped)" % (len(addrs), len(unknown)))
    c, port = _open(a.port)
    live = _read_many(c, addrs)
    bad = {}
    for q in addrs:
        if live.get(q) != union[q]:
            owners = [t for t in src if q in src[t]]
            bad[q] = (live.get(q), union[q], owners)
    if not bad:
        print("[CLEAN] every known patch qword equals stock — camera is unpatched.")
        return 0
    print("[DIRTY] %d / %d qwords drifted from stock:" % (len(bad), len(addrs)))
    for q in sorted(bad):
        lv, st, own = bad[q]
        print("  0x%09X live=0x%016x stock=0x%016x  <- %s"
              % (q, lv if lv is not None else -1, st, ",".join(own)))
    return 1


def cmd_fix(a):
    src, union = collect()
    addrs = [q for q in union if union[q] is not None]
    print("fix: %d candidate qwords" % len(addrs))
    c, port = _open(a.port)
    live = _read_many(c, addrs)
    drift = [q for q in addrs if live.get(q) != union[q]]
    if not drift:
        print("[CLEAN] nothing to do.")
        return 0
    print("to restore: %d qwords" % len(drift))
    if not a.yes:
        for q in sorted(drift)[:20]:
            print("  0x%09X 0x%016x -> 0x%016x" % (q, live[q], union[q]))
        print("re-run with --yes to write.")
        return 0
    n = 0
    for q in sorted(drift):
        mp._cmd(c, "eq %x %016x" % (q, union[q]), 0.6)
        n += 1
        if n % 20 == 0:
            print("  wrote %d/%d" % (n, len(drift)))
    print("  wrote %d; verifying..." % n)
    live2 = _read_many(c, drift)
    left = [q for q in drift if live2.get(q) != union[q]]
    if left:
        print("[FAIL] %d qwords still differ after restore:" % len(left))
        for q in left[:20]:
            print("  0x%09X live=0x%016x stock=0x%016x" % (q, live2[q], union[q]))
        return 1
    print("[OK] camera restored to stock at every known patch address.")
    return 0


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("scan", cmd_scan), ("fix", cmd_fix), ("list", cmd_list)):
        p = sub.add_parser(name)
        if name != "list":
            p.add_argument("--port", default=None)
        if name == "fix":
            p.add_argument("--yes", action="store_true")
        p.set_defaults(fn=fn)
    a = ap.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    raise SystemExit(main())

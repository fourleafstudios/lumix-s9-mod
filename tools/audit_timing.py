#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""audit_timing.py - frequency/physics audit for every 100p / 120p mode.

Answers one question before any patch is written: does this mode's *sensor timing*
agree with the menu it rides, and does it avoid every pitfall already paid for?

Invariants (each one is a past failure, not a theory)
  T1  LUT: the five FHD-HFR slots all resolve to one drv
  T2  row: the timing row the mode patches reports (drv, fps*100, ptr) that match
      the mode's own declaration - a 119.88p mode must NOT write 10000
  T3  block: pxclk*1000 / (hmax*vmax) must equal the target fps within 0.15
  T4  parity: vmax and ws5 must be EVEN (FW 0210: 96/96 stock blocks are even;
      the historic S7c failure was odd vmax=2069 on IMX410 RGGB)
  T5  min_vmax: drv=0x09 full-height needs vmax >= 2068 (blueprint per-mode value)
  T6  scratch: the block must live inside the 4 KiB scratch window, 16B aligned
  T7  stock-match: every qword the mode writes must currently equal stock
      (skipped offline; run s9stock.py scan for the live half)

Usage
    python -X utf8 tools/audit_timing.py            # all modes
    python -X utf8 tools/audit_timing.py --only E   # only exp E1..E10
"""
from __future__ import annotations

import argparse
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "experimental_hfr_120p_untested", "tools"))

import mlmode_s9 as base  # noqa: E402

PXCLK_KHZ = 96000          # 96 MHz timing-domain pixel clock (block word 0)
MIN_VMAX_0x09 = 2068       # drv=0x09 full-height readout floor
FPS_TOL = 0.15

# mode -> (menu fps, min_vmax, region)
SPEC = {
    # --- verified 100p ---
    "2kog_120p":        (100.00, MIN_VMAX_0x09, "PAL"),
    "2kog_120p_1352":   (100.00, 1352, "PAL"),
    "2kog_120p_2x2":    (100.00, MIN_VMAX_0x09, "PAL"),
    "24k_og_100p":      (100.00, MIN_VMAX_0x09, "PAL"),
    "3kog_100p":        (100.00, MIN_VMAX_0x09, "PAL"),
    "3kog_100p_exp":    (100.00, MIN_VMAX_0x09, "PAL"),
    "3k_cs_120p":       (100.00, 0, "PAL"),
    "3k_us_120p":       (100.00, 0, "PAL"),
    # --- experimental ---
    "24k_og_120p_h374": (119.88, MIN_VMAX_0x09, "NTSC"),
    "3kog_120p_h374":   (119.88, MIN_VMAX_0x09, "NTSC"),
    "3kog_120p_h384":   (119.88, MIN_VMAX_0x09, "NTSC"),
    "3kog_120p_2t":     (119.88, MIN_VMAX_0x09, "NTSC"),
    "3k169_120p_stock": (119.88, 1700, "NTSC"),
    "3k169_120p_h374":  (119.88, MIN_VMAX_0x09, "NTSC"),
    "cs6k_100p_stock18": (100.00, 0, "PAL"),
    "cs6k_120p_04":     (119.88, 0, "NTSC"),
    "cs46k_120p_2t":    (119.88, 0, "NTSC"),
    "cs6k_100p_0c":     (100.00, 0, "PAL"),
}


def _load():
    _, p06, _, p09 = base._load_bins()
    return p06, p09


def _stock(p06, p09, qva):
    return base._read_stock_qword(p06, p09, qva)


class RAM:
    def __init__(self, p06, p09):
        self.p06, self.p09 = p06, p09

    def q(self, qva):
        return _stock(self.p06, self.p09, qva)

    def u32(self, va):
        qva = va & ~7
        return struct.unpack_from("<I", struct.pack("<Q", self.q(qva)), va & 7)[0]


def audit_one(name, info, p06, p09, spec):
    menu_fps, min_vmax, region = spec
    ops = info["build"](False)
    qs = base._compile_qwords(ops, p06, p09)
    ram = RAM(p06, p09)
    patched = {}
    for qva, _stk, pat, _scr in qs:
        patched[qva] = pat

    def rd_u32(va):
        qva = va & ~7
        q = patched.get(qva, ram.q(qva))
        return struct.unpack_from("<I", struct.pack("<Q", q), va & 7)[0]

    fails, notes = [], []

    # T1 LUT
    drvs = {rd_u32(base.LUT_DRV_BASE + s * 4) for s in base.LUT_SLOTS_FHD_HFR}
    if len(drvs) != 1:
        fails.append("T1 LUT 槽不一致 %s" % sorted("0x%02X" % d for d in drvs))
        drv = sorted(drvs)[0]
    else:
        drv = drvs.pop()

    # T2/T3/T4/T5/T6 timing row
    row = None
    for qva in patched:
        if base.TIMING_ROW_3K100_VA - 8 <= qva <= base.SCR_CTU_BASE + 0x400:
            pass
    # discover the row by looking for a patched qword whose low u32 == drv and high u32 looks like fps*100
    cand = []
    for qva in sorted(patched):
        if not (0x11E300000 <= qva <= 0x11E400000):
            continue
        q = patched[qva]
        drv_w = q & 0xFFFFFFFF
        fps_w = (q >> 32) & 0xFFFF
        if drv_w == drv and fps_w in (10000, 11988, 5994, 5000, 4795, 4800, 11909):
            cand.append((qva, fps_w))
    if not cand:
        notes.append("T2 未改时序行（走原厂时序）")
    else:
        rowq, fps_w = cand[0]
        if abs(fps_w / 100.0 - menu_fps) > 0.5:
            fails.append("T2 时序行 fps=%d(%.2fp) 与菜单 %.2fp 不符" % (fps_w, fps_w / 100.0, menu_fps))
        # pointer
        ptrq = patched.get(rowq + 8, ram.q(rowq + 8))
        ptr = struct.unpack("<Q", struct.pack("<Q", ptrq))[0]
        if not (base.SCR_CTU_BASE <= ptr < base.SCR_CTU_BASE + 0x1000):
            notes.append("T2 时序行指向非 scratch 0x%X" % ptr)
        else:
            if ptr % 16:
                fails.append("T6 时序块 0x%X 未 16B 对齐" % ptr)
            blk = [rd_u32(ptr + 4 * i) for i in range(10)]
            # block layout (stock 0x11E3EC1D8 drv=0x09 455x1760):
            #   w0 = pxclk kHz (96000)  w2 = hmax in BOTH u16 halves  w3 = vmax  w5 = ws5
            pxclk = blk[0]
            hmax = blk[2] & 0xFFFF
            vmax = blk[3] & 0xFFFF
            ws5 = blk[5] & 0xFFFF
            if pxclk != PXCLK_KHZ:
                fails.append("T3 像素时钟 %d kHz != 96000 kHz (96 MHz)" % pxclk)
            if hmax == 0 or vmax == 0:
                fails.append("T3 hmax/vmax 为 0")
            else:
                fps = PXCLK_KHZ * 1000.0 / (hmax * vmax)
                if abs(fps - menu_fps) > FPS_TOL:
                    fails.append("T3 %.3fp 偏离 %.2fp 超 %.2f" % (fps, menu_fps, FPS_TOL))
                if vmax % 2 or ws5 % 2:
                    fails.append("T4 奇偶违例 vmax=%d ws5=%d（必须都是偶数）" % (vmax, ws5))
                if min_vmax and vmax < min_vmax:
                    fails.append("T5 vmax=%d < 下限 %d（消隐不足）" % (vmax, min_vmax))
                notes.append("row@0x%X fps=%d blk@0x%X pxclk=%d hmax=%d vmax=%d ws5=%d -> %.3fp"
                             % (rowq, fps_w, ptr, pxclk, hmax, vmax, ws5, fps))
    # full-height sanity for drv=0x09 without row patch
    if not cand and drv == 0x09:
        notes.append("T2 未改行，drv=0x09 用库存时序（须与原厂 fps 一致）")

    return drv, fails, notes, len(qs)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default=None, help="仅名字含该子串的模式")
    a = ap.parse_args()

    p06, p09 = _load()
    engines = [("base", base, "MODES")]
    try:
        import mlmode_s9_hfr_exp as e
        engines.append(("exp", e, "MODES"))
    except Exception as ex:
        print("[warn] exp 不可用: %s" % ex)

    total_fail = 0
    for tag, mod, attr in engines:
        table = getattr(mod, attr, {})
        for name in sorted(table):
            if name not in SPEC:
                continue
            if a.only and a.only not in name:
                continue
            drv, fails, notes, nq = audit_one(name, table[name], p06, p09, SPEC[name])
            menu_fps, min_vmax, region = SPEC[name]
            status = "FAIL" if fails else "ok  "
            print("[%s] %-18s %-4s drv=0x%02X menu=%.2fp qwords=%3d" % (status, name, region, drv, menu_fps, nq))
            for f in fails:
                print("        !! " + f)
            for n in notes:
                print("         . " + n)
            total_fail += len(fails)
    print("")
    if total_fail:
        print("TIMING AUDIT FAILED (%d)" % total_fail)
        return 1
    print("TIMING AUDIT PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""hfr120_exp_suite.py — 3K OG 120 / 3K 16:9 120 / 6K 宽银幕 120 实验蓝图离线深度校验与真机测试总控。

覆盖 3 条实验赛道、10 个受控变量蓝图（全部 100% RAM-only，默认 --no-lv）：
  Track X1 · 3K OG 120 (3:2 Open Gate @119.88p)   : E1..E4
  Track X2 · 3K 16:9 120 (OG vs 16:9 对照 @119.88p): E5..E6
  Track X3 · 6K 宽银幕 120/100 (2-col 双核 HEVC)   : E7..E10

用法：
  python -X utf8 tools/hfr120_exp_suite.py verify            # 12 项离线深度校验 + 生成/比对 SD 卡 .TXT
  python -X utf8 tools/hfr120_exp_suite.py plan              # 打印真机实测执行顺序与决策树
  python -X utf8 tools/hfr120_exp_suite.py install E1 --port COM3 [--dry-run]
  python -X utf8 tools/hfr120_exp_suite.py restore E1 --port COM3
"""
from __future__ import annotations

import argparse
import os
import struct
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

import mlmode_s9 as m9  # noqa: E402
import mls9txt as mtxt  # noqa: E402

# E1..E10 已从正式引擎隔离到 experimental_hfr_120p_untested/tools/mlmode_s9_hfr_exp.py，
# 这里按 mode 归属动态选引擎，正式 15 档仍走 tools/mlmode_s9.py。
EXP_TOOLS = ROOT / "experimental_hfr_120p_untested" / "tools"
if str(EXP_TOOLS) not in sys.path:
    sys.path.insert(0, str(EXP_TOOLS))
try:
    import mlmode_s9_hfr_exp as mexp  # noqa: E402
    _EXP_ERR = None
except Exception as _e:  # 探索模块缺失不应让正式档的校验也跑不了
    mexp = None
    _EXP_ERR = _e


def _mod_of(mode: str):
    """返回拥有该 mode 的引擎模块（正式档 -> m9，E1..E10 -> mexp）。"""
    if mode in m9.MODES:
        return m9
    if mexp is not None and mode in mexp.MODES:
        return mexp
    raise AssertionError(
        "Missing mode %s in mlmode_s9.MODES nor mlmode_s9_hfr_exp.MODES%s"
        % (mode, (" (exp import failed: %r)" % (_EXP_ERR,)) if _EXP_ERR else ""))


def _script_rel(mode: str) -> str:
    """该 mode 对应的 USB 入口脚本（相对仓库根，供 plan 打印可复制命令）。"""
    return ("tools/mlmode_s9.py" if _mod_of(mode) is m9
            else "experimental_hfr_120p_untested/tools/mlmode_s9_hfr_exp.py")

# 10 个实验蓝图元数据（按推荐真机测试顺序排列）
BLUEPRINTS: List[Dict] = [
    # ---- Track X1: 3K OG 120 ----
    {
        "id": "E1", "track": "X1 · 3K OG 120", "mode": "24k_og_120p_h374",
        "region": "NTSC", "menu_fps": 119.88, "lookup_fps": 11988,
        "w": 2400, "h": 1600, "crop": (5952, 3968),
        "drv": 0x09, "min_hmax": 350, "min_vmax": 2068,
        "tile_2col": None, "level": 51, "bitrate": (144_000_000, 150_000),
        "role": "探路锚点：460 MP/s < S12 已验证上限，纯测 drv=0x09 2012行能否跑 119.88p",
    },
    {
        "id": "E2", "track": "X1 · 3K OG 120", "mode": "3kog_120p_h374",
        "region": "NTSC", "menu_fps": 119.88, "lookup_fps": 11988,
        "w": 2880, "h": 1920, "crop": (5952, 3968),
        "drv": 0x09, "min_hmax": 350, "min_vmax": 2068,
        "tile_2col": None, "level": 52, "bitrate": (144_000_000, 150_000),
        "role": "主力冲刺：保 V-blank (+74行对齐 S12，偶数 vmax=2142)，测 1-col 单核能否顶住 663 MP/s",
    },
    {
        "id": "E3", "track": "X1 · 3K OG 120", "mode": "3kog_120p_h384",
        "region": "NTSC", "menu_fps": 119.88, "lookup_fps": 11988,
        "w": 2880, "h": 1920, "crop": (5952, 3968),
        "drv": 0x09, "min_hmax": 350, "min_vmax": 2068,
        "tile_2col": None, "level": 52, "bitrate": (144_000_000, 150_000),
        "role": "时序对照：若 hmax=374 不出图，放宽 H-blank 至 384 (+34) / 偶数 vmax=2086 (+18)",
    },
    {
        "id": "E4", "track": "X1 · 3K OG 120", "mode": "3kog_120p_2t",
        "region": "NTSC", "menu_fps": 119.88, "lookup_fps": 11988,
        "w": 2880, "h": 1920, "crop": (5952, 3968),
        "drv": 0x09, "min_hmax": 350, "min_vmax": 2068,
        "tile_2col": (1440, 1440), "level": 52, "bitrate": (192_000_000, 200_000),
        "role": "双核逃生舱：若 E1 PASS 但 E2 掉帧/卡死，切 2-col (331 MP/s/核)",
    },
    # ---- Track X2: 3K 16:9 120 ----
    {
        "id": "E5", "track": "X2 · 3K 16:9 120", "mode": "3k169_120p_stock",
        "region": "NTSC", "menu_fps": 119.88, "lookup_fps": 11988,
        "w": 2880, "h": 1600, "crop": (5952, 3312),
        "drv": 0x09, "min_hmax": 350, "min_vmax": 1700,  # stock 0x11E3EC1D8 uses vmax=1760
        "tile_2col": None, "level": 52, "bitrate": (144_000_000, 150_000),
        "role": "原厂时序零改验证：直用松下自带 drv=0x09 11988 行 (455x1760/ws62)",
    },
    {
        "id": "E6", "track": "X2 · 3K 16:9 120", "mode": "3k169_120p_h374",
        "region": "NTSC", "menu_fps": 119.88, "lookup_fps": 11988,
        "w": 2880, "h": 1600, "crop": (5952, 3312),
        "drv": 0x09, "min_hmax": 350, "min_vmax": 2068,
        "tile_2col": None, "level": 52, "bitrate": (144_000_000, 150_000),
        "role": "OG vs 16:9 严格对照：与 E2 同驱动/同时序，仅降高至 552.4 MP/s (= S12)",
    },
    # ---- Track X3: 6K 宽银幕 120 / 100 ----
    {
        "id": "E7", "track": "X3 · 6K 宽银幕 120", "mode": "cs6k_100p_stock18",
        "region": "PAL", "menu_fps": 100.00, "lookup_fps": 10000,
        "w": 5952, "h": 1280, "crop": (5952, 2512),
        "drv": 0x18, "min_hmax": 519, "min_vmax": 1370,
        "tile_2col": (2976, 2976), "level": 60, "bitrate": (192_000_000, 200_000),
        "role": "6K 双核探路锚点：零传感器/时序修改 (原厂 drv=0x18 100p)，纯测 2-col 5952 HEVC",
    },
    {
        "id": "E8", "track": "X3 · 6K 宽银幕 120", "mode": "cs6k_120p_04",
        "region": "NTSC", "menu_fps": 119.88, "lookup_fps": 11988,
        "w": 5952, "h": 1280, "crop": (5952, 2512),
        "drv": 0x04, "min_hmax": 350, "min_vmax": 1358,
        "tile_2col": (2976, 2976), "level": 60, "bitrate": (192_000_000, 200_000),
        "role": "真 6K 宽银幕 120 主力：drv=0x04 1x3 满宽 5952，2.37:1 裁切 (后期 1.96x 反挤压)，913 MP/s",
    },
    {
        "id": "E9", "track": "X3 · 6K 宽银幕 120", "mode": "cs46k_120p_2t",
        "region": "NTSC", "menu_fps": 119.88, "lookup_fps": 11988,
        "w": 4608, "h": 1920, "crop": (5952, 2480),
        "drv": 0x04, "min_hmax": 350, "min_vmax": 1358,
        "tile_2col": (2304, 2304), "level": 60, "bitrate": (192_000_000, 200_000),
        "role": "免反挤压方像素 2.40:1 极限：4608x1920 @119.88p = 1060.6 MP/s (踩 L6.0 上限)",
    },
    {
        "id": "E10", "track": "X3 · 6K 宽银幕 100 (1x1)", "mode": "cs6k_100p_0c",
        "region": "PAL", "menu_fps": 100.00, "lookup_fps": 10000,
        "w": 5952, "h": 1792, "crop": (5952, 1792),
        "drv": 0x0C, "min_hmax": 350, "min_vmax": 2402,
        "tile_2col": (2976, 2976), "level": 60, "bitrate": (192_000_000, 200_000),
        "role": "真 1x1 无抽行 6K 宽银幕 100p：drv=0x0C (物理极限~111p)，3.32:1 像素 1:1，1066.6 MP/s",
    },
]

BP_BY_ID = {b["id"].upper(): b for b in BLUEPRINTS}
BP_BY_MODE = {b["mode"]: b for b in BLUEPRINTS}


class SimRAM:
    """In-memory overlay of P06, P09, and SCR_CTU_BASE for post-patch readback verification."""

    def __init__(self, p06: bytes, p09: bytes):
        self.p06 = bytearray(p06)
        self.p09 = bytearray(p09)
        self.scr = bytearray(0x1000)

    def write_qword(self, qva: int, val: int) -> None:
        raw = struct.pack("<Q", val)
        if m9.P06_BASE <= qva <= m9.P06_BASE + len(self.p06) - 8:
            off = qva - m9.P06_BASE
            self.p06[off:off + 8] = raw
        elif m9.P09_BASE <= qva <= m9.P09_BASE + len(self.p09) - 8:
            off = qva - m9.P09_BASE
            self.p09[off:off + 8] = raw
        elif m9.SCR_CTU_BASE <= qva <= m9.SCR_CTU_BASE + len(self.scr) - 8:
            off = qva - m9.SCR_CTU_BASE
            self.scr[off:off + 8] = raw
        else:
            raise AssertionError(f"Write VA 0x{qva:X} outside P06/P09/SCR!")

    def read(self, va: int, n: int) -> bytes:
        if m9.P06_BASE <= va and va + n <= m9.P06_BASE + len(self.p06):
            off = va - m9.P06_BASE
            return bytes(self.p06[off:off + n])
        if m9.P09_BASE <= va and va + n <= m9.P09_BASE + len(self.p09):
            off = va - m9.P09_BASE
            return bytes(self.p09[off:off + n])
        if m9.SCR_CTU_BASE <= va and va + n <= m9.SCR_CTU_BASE + len(self.scr):
            off = va - m9.SCR_CTU_BASE
            return bytes(self.scr[off:off + n])
        raise AssertionError(f"Read VA 0x{va:X} (+{n}) outside P06/P09/SCR!")

    def u16(self, va: int) -> int:
        return struct.unpack("<H", self.read(va, 2))[0]

    def u32(self, va: int) -> int:
        return struct.unpack("<I", self.read(va, 4))[0]

    def u64(self, va: int) -> int:
        return struct.unpack("<Q", self.read(va, 8))[0]


def _decode_movz(insn: int) -> Tuple[int, int]:
    assert (insn & 0xFFE00000) == 0x52800000, f"Not MOVZ Wd,#imm16: 0x{insn:08X}"
    return (insn & 31), ((insn >> 5) & 0xFFFF)


def verify_one(bp: Dict, p06: bytes, p09: bytes, build_txt: bool = True) -> List[str]:
    """Run all 12 offline hardware-safety & architectural invariants on one blueprint."""
    mode = bp["mode"]
    me = _mod_of(mode)
    ops_nolv = me.MODES[mode]["build"](False)
    ops_lv = me.MODES[mode]["build"](True)
    qwords = me._compile_qwords(ops_nolv, p06, p09)
    _ = me._compile_qwords(ops_lv, p06, p09)  # ensure with_lv also compiles cleanly

    # Invariant 1 & 2: Scratch-before-FW order, 8B alignment, WRITE_RANGES + zero EEPROM, no LV hook in --no-lv
    seen_fw = False
    for qva, stk, pat, is_scr in qwords:
        assert (qva & 7) == 0, f"Unaligned qva 0x{qva:X}"
        mtxt.check_writable(qva, 8)
        if not is_scr:
            seen_fw = True
        else:
            assert not seen_fw, f"Scratch write 0x{qva:X} appeared AFTER FW write!"
        assert not (me.LV_LB_WRAP_BASE <= qva < me.LV_LB_WRAP_BASE + 52), \
            f"--no-lv mode touched LV hook @ 0x{qva:X}!"

    # Apply to simulated RAM
    ram = SimRAM(p06, p09)
    for qva, _stk, pat, _is_scr in qwords:
        ram.write_qword(qva, pat)

    # Invariant 3: LUT slots [49, 50, 52, 53, 54] all equal target drv
    for slot in me.LUT_SLOTS_FHD_HFR:
        got = ram.u32(me.LUT_DRV_BASE + slot * 4)
        assert got == bp["drv"], f"LUT slot {slot} = 0x{got:X} != 0x{bp['drv']:X}"

    # Invariant 4: Timing table lookup (drv, lookup_fps) resolves & passes timing physics
    matches = []
    for idx in range(96):
        rva = 0x11E3F58C0 + idx * 16
        r_drv = ram.u32(rva)
        r_fps = ram.u16(rva + 4)
        r_ptr = ram.u64(rva + 8)
        if r_drv == bp["drv"] and r_fps == bp["lookup_fps"]:
            matches.append((rva, r_ptr))
    assert len(matches) == 1, f"Expected 1 timing match for (0x{bp['drv']:02X}, {bp['lookup_fps']}), got {matches}"
    t_row_va, t_blk_va = matches[0]
    blk = struct.unpack("<10I", ram.read(t_blk_va, 40))
    pxclk = blk[0]
    hmax = blk[2] & 0xFFFF
    hmax2 = blk[2] >> 16
    vmax = blk[3] & 0xFFFF
    ws5 = blk[5]
    assert pxclk == 96000, f"Unexpected pxclk={pxclk}"
    assert hmax == hmax2, f"hmax mismatch {hmax} vs {hmax2}"
    assert hmax >= bp["min_hmax"], f"hmax={hmax} < min_hmax={bp['min_hmax']}"
    assert vmax >= bp["min_vmax"], f"vmax={vmax} < min_vmax={bp['min_vmax']}"
    # Invariant 13 (Audit #1): 96/96 stock FW 0210 timing blocks enforce EVEN vmax and EVEN ws5 (Bayer RGGB parity)
    assert vmax % 2 == 0, f"ODD vmax={vmax} violates 96/96 stock Bayer RGGB parity!"
    assert ws5 % 2 == 0, f"ODD ws5={ws5} violates 96/96 stock parity!"
    actual_fps = (pxclk * 1000.0) / (hmax * vmax)
    fps_err_pct = abs(actual_fps - bp["menu_fps"]) / bp["menu_fps"] * 100.0
    assert fps_err_pct < 0.05, f"FPS error too high: {actual_fps:.4f} vs {bp['menu_fps']} ({fps_err_pct:.4f}%)"
    if bp["drv"] == 0x04:
        assert blk[1] == 0xFFFE0000 and blk[8] == 0xFFFC0000, \
            f"drv=0x04 tail corrupted: b1=0x{blk[1]:X} w8=0x{blk[8]:X}"

    # Invariant 14: Verify crop_wh fits inside P06 Master Sensor Driver active window (in 6K sensor coordinates)
    drv_tbl_va = 0x11E3F52D8 + bp["drv"] * 16
    assert ram.u32(drv_tbl_va) == bp["drv"], f"Sensor driver table mismatch for 0x{bp['drv']:02X}"
    drv_ptr = ram.u64(drv_tbl_va + 8)
    hbin = ram.u16(drv_ptr + 0x20)
    vbin = ram.u16(drv_ptr + 0x22)
    act_w = ram.u16(drv_ptr + 0x3A)
    act_h = ram.u16(drv_ptr + 0x3C)
    drv_min_h = ram.u16(drv_ptr + 0x4C)
    assert hmax >= drv_min_h, f"hmax={hmax} < P06 drv_spec.min_hmax={drv_min_h}"
    cw, ch = bp["crop"]
    assert cw <= act_w * hbin and ch <= act_h * vbin, \
        f"crop {cw}x{ch} exceeds drv=0x{bp['drv']:02X} sensor window {act_w*hbin}x{act_h*vbin} ({hbin}x{vbin})"

    # Invariant 5: ISP Crop table + all 4 hardcoded FHD calc_crop MOVZ sites
    for cva in (m9.ISP_CROP_GRP1_VAS + m9.ISP_CROP_FF_16_9_VAS + m9.ISP_CROP_3KOG_APSC_VAS):
        assert ram.u32(cva) == cw and ram.u32(cva + 4) == ch, f"ISP crop mismatch @0x{cva:X}"
    for va, exp_v in ((0x11CBEA68C, cw), (0x11CBEA694, ch), (0x11CBEA654, cw), (0x11CBEA65C, ch)):
        _rd, imm = _decode_movz(ram.u32(va))
        assert imm == exp_v, f"calc_crop MOVZ @0x{va:X} = {imm} != {exp_v}"

    # Invariant 6: All 6 P06 FHD dim sites + all 4 P09 VCL FHD W/H sites
    w, h = bp["w"], bp["h"]
    assert w % 32 == 0 and h % 32 == 0, f"Resolution {w}x{h} not 32px CTU aligned!"
    for va, exp_v in (
        (0x11C784408, w), (0x11C784410, h),
        (0x11CA8DEE4, w), (0x11CA8DEE8, h),
        (0x11CBEA860, w), (0x11CBEA85C, h),
    ):
        _rd, imm = _decode_movz(ram.u32(va))
        assert imm == exp_v, f"P06 dim @0x{va:X} = {imm} != {exp_v}"
    for va in m9.VCL_FHD_W_VAS:
        _rd, imm = _decode_movz(ram.u32(va))
        assert imm == w, f"P09 VCL W @0x{va:X} = {imm} != {w}"
    for va in m9.VCL_FHD_H_VAS:
        _rd, imm = _decode_movz(ram.u32(va))
        assert imm == h, f"P09 VCL H @0x{va:X} = {imm} != {h}"

    # Invariant 7: All 5 FHD_HFR_DESCS
    mb_w = w >> 4
    mb_h = (h + 15) >> 4
    s0_exp = mb_h // 2
    s1_exp = mb_h - s0_exp
    mbs_exp = mb_w * s0_exp
    for dva, _sl in m9.FHD_HFR_DESCS:
        assert ram.u32(dva + 0x04) == w and ram.u32(dva + 0x08) == h
        assert ram.u32(dva + 0x18) == bp["level"], f"DESC level @0x{dva:X} = {ram.u32(dva+0x18)} != {bp['level']}"
        assert ram.u32(dva + 0x2C) == bp["bitrate"][0]
        assert ram.u32(dva + 0x30) == bp["bitrate"][1]
        assert ram.u32(dva + 0x40) == s0_exp and ram.u32(dva + 0x48) == s1_exp and ram.u32(dva + 0x4C) == mbs_exp

    # Invariant 8: All 4 FHD TILE entries (1-col or 2-col structural verification)
    ctu_h = h // 32
    for name, (eva, orig_rva, orig_wva) in (
        ("4RA", m9.TILE_FHD_1T_4RA), ("4RB", m9.TILE_FHD_1T_4RB),
        ("4RC", m9.TILE_FHD_1T_4RC), ("4RD", m9.TILE_FHD_1T_4RD),
    ):
        col_ptr = ram.u64(eva + 0x00)
        row_ptr = ram.u64(eva + 0x08)
        f10 = ram.u64(eva + 0x10)
        f20 = ram.u64(eva + 0x20)
        f28 = ram.u64(eva + 0x28)
        r_ptr = ram.u64(eva + 0x40)
        w_ptr = ram.u64(eva + 0x48)
        rows = [ram.u16(row_ptr + i * 2) for i in range(6)]
        assert rows[0] == 4 and rows[4] == 0, f"TILE {name} row header invalid: {rows}"
        r_last = ctu_h - sum(rows[1:4])
        assert r_last > 0 and max(rows[1:4] + [r_last]) - min(rows[1:4] + [r_last]) <= 1, \
            f"TILE {name} unbalanced CTU rows: {rows[1:4]} + [{r_last}] vs ctu_h={ctu_h}"
        if bp["tile_2col"] is not None:
            w0, w1 = bp["tile_2col"]
            cols = [ram.u16(col_ptr + i * 2) for i in range(3)]
            assert cols == [2, w0 // 32, 0], f"TILE {name} 2-col cols={cols}"
            assert f10 == 0x11D63285A and f20 == 0x11D51DCFA and f28 == 0x11D51DD10
            rects = list(struct.unpack("<20I", ram.read(r_ptr, 80)))
            exp_rects = [2, 0, 0, 0, 0, 0, w0, h, w, h, 0, 2, 0, 0, w0, 0, w1, h, w, h]
            assert rects == exp_rects, f"TILE {name} 2-col rects mismatch: {rects}"
            wh = list(struct.unpack("<8I", ram.read(w_ptr, 32)))
            assert wh == [w0, h, w1, h, 0, 0, 0, 0], f"TILE {name} 2-col WH mismatch: {wh}"
        else:
            assert f10 == 0x11D632850 and f20 == 0x11D51DCF0
            assert ram.u32(w_ptr) == w and ram.u32(w_ptr + 4) == h

    # Invariant 9: Pixel-rate vs HEVC Level ceiling
    mpps = w * h * actual_fps / 1e6
    lvl_cap = {51: 534.77, 52: 1069.55, 60: 1069.55}[bp["level"]]
    assert mpps <= lvl_cap, f"Pixel rate {mpps:.1f} MP/s exceeds HEVC L{bp['level']/10:.1f} cap {lvl_cap}!"

    # Invariant 11: Build & round-trip verify SD-card .TXT script
    txt_info = ""
    if build_txt:
        scr = mtxt.build_mode(mode)
        out_path = Path(mtxt.outdir()) / (scr.name + ".TXT")
        body = scr.text()
        out_path.write_bytes(body)
        assert body.endswith(b"\r") and b"\n" not in body, f"{out_path.name} must be CR-only!"
        eq_pairs = []
        for ln in body.decode("ascii").split("\r"):
            if ln.startswith("eq "):
                parts = ln.split()
                assert len(parts) == 3
                va_i = int(parts[1], 16)
                val_i = int(parts[2], 16)
                mtxt.check_writable(va_i, 8)
                eq_pairs.append((va_i, val_i))
        exp_eq = [(qva, pat) for qva, stk, pat, _s in qwords if stk != pat]
        assert eq_pairs == exp_eq, f"SD .TXT mismatch for {mode}: {len(eq_pairs)} vs {len(exp_eq)}"
        txt_info = f"{out_path.name} ({len(eq_pairs)} eq, {len(body)} B)"

    n_scr = sum(1 for x in qwords if x[3])
    n_fw = len(qwords) - n_scr
    t_kind = f"2-col({bp['tile_2col'][0]}+{bp['tile_2col'][1]})" if bp["tile_2col"] else "1-col"
    per_core = mpps / (2.0 if bp["tile_2col"] else 1.0)
    return [
        f"[PASS] {bp['id']:3s} | {mode:18s} | {w}x{h} @{actual_fps:6.2f}p ({bp['region']:4s}) | "
        f"drv=0x{bp['drv']:02X} {hmax}x{vmax}/ws{ws5} | {t_kind:16s} L{bp['level']/10:.1f} | "
        f"{mpps:6.1f} MP/s ({per_core:5.1f}/核) | {n_scr:2d}scr+{n_fw:3d}fw | {txt_info}"
    ]


def cmd_verify(args) -> int:
    p06_path, p06, p09_path, p09 = m9._load_bins()
    print(f"=== HFR 120p/100p 实验蓝图 14 项离线深度校验 (FW 0210) ===")
    print(f"  P06: {os.path.basename(p06_path)} ({len(p06):,} B)")
    print(f"  P09: {os.path.basename(p09_path)} ({len(p09):,} B)")
    print()

    # Invariant 10: Existing 15 modes regression check
    exp_set = {b["mode"] for b in BLUEPRINTS}
    legacy = [k for k in m9.MODES if k not in exp_set]
    for k in legacy:
        m9._compile_qwords(m9.MODES[k]["build"](True), p06, p09)
        m9._compile_qwords(m9.MODES[k]["build"](False), p06, p09)
    print(f"  [PASS] 既有 {len(legacy)} 档回归编译零破坏（with_lv & --no-lv 全通过）\n")

    ok = 0
    for bp in BLUEPRINTS:
        lines = verify_one(bp, p06, p09, build_txt=not args.no_txt)
        for ln in lines:
            print("  " + ln)
        ok += 1

    print(f"\n=== ALL {ok}/{len(BLUEPRINTS)} BLUEPRINTS PASSED ALL 14 INVARIANTS (100% READY FOR HW TEST) ===")
    return 0


def _sha256_of(path: Path) -> str:
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def _fingerprint() -> str:
    """返回本次运行的脚本版本指纹：可回溯"这批真机数据是哪版代码跑出来的"。

    组成（全部离线可查）：
      self   —— 本文件 sha256 前 12 位 + mtime(UTC, %Y%m%dT%H%M%SZ) + size
      engine —— 实际被 plan 引用的三个引擎文件的同格式指纹
      git    —— 若仓库可用，附 HEAD 短 hash 与工作区是否 dirty
    形如：self=ab12cd34ef56@20261208T132000Z/26463 engine=mlmode_s9:... git=539c056+clean
    """
    import datetime

    def _one(p: Path) -> str:
        try:
            st = p.stat()
            ts = datetime.datetime.utcfromtimestamp(st.st_mtime).strftime("%Y%m%dT%H%M%SZ")
            return "%s@%s/%d" % (_sha256_of(p)[:12], ts, st.st_size)
        except Exception as e:  # 文件缺失不应让 plan 崩
            return "unreadable(%s)" % type(e).__name__

    parts = ["self=" + _one(Path(__file__).resolve())]
    engines = [HERE / "mlmode_s9.py", HERE / "mls9txt.py"]
    if mexp is not None:
        engines.append(Path(mexp.__file__).resolve())
    eng = []
    for p in engines:
        eng.append("%s:%s" % (p.stem, _one(p)))
    parts.append("engine=" + ",".join(eng))

    try:
        head = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"], cwd=str(ROOT),
            stderr=subprocess.DEVNULL, timeout=5,
        ).decode("ascii", "replace").strip()
        dirty = subprocess.check_output(
            ["git", "status", "--porcelain"], cwd=str(ROOT),
            stderr=subprocess.DEVNULL, timeout=5,
        ).decode("utf-8", "replace").strip()
        parts.append("git=%s+%s" % (head or "?", "dirty" if dirty else "clean"))
    except Exception:
        parts.append("git=unavailable")
    return " ".join(parts)


def cmd_plan(_args) -> int:
    print("=== LUMIX DC-S9 HFR 120p/100p 真机实测执行清单（按顺序逐档测试）===")
    print("纪律：每次切档前必须 restore 或真断电扣电池 5 秒；全程关电子防抖(E-Stab OFF)；全程 --no-lv；画质选 HEVC 10-bit 4:2:0 150M。\n")
    cur_track = None
    for bp in BLUEPRINTS:
        if bp["track"] != cur_track:
            cur_track = bp["track"]
            print(f"\n--- {cur_track} ---")
        mpps = bp["w"] * bp["h"] * bp["menu_fps"] / 1e6
        print(f"  [{bp['id']}] {bp['mode']}  ({bp['w']}x{bp['h']} @{bp['menu_fps']:.2f}p {bp['region']}, {mpps:.1f} MP/s)")
        print(f"       目的: {bp['role']}")
        _rel = _script_rel(bp["mode"])
        print(f"       USB : python -X utf8 {_rel} install {bp['mode']} --no-lv --port COM3")
        print(f"       SD卡: script A:\\S9_{bp['mode'].upper()}.TXT")

    # ---- Round 1B: 4:2:2 编码路径试验（PAL 段内，不增加制式切换） ----
    try:
        import mlmode_s9_422_exp as x422
        print("\n--- Round 1B · PAL · 4:2:2 编码路径（Round 1 之后执行，仍属 PAL 段）---")
        print("门控: 1B.1 无文件/绿屏 -> 整块 4:2:2 停止，直接进 Round 2。")
        print("纪律: 每档画质切走再切回、录 >=5 秒；切档前 restore 或扣电池 5 秒（共用同一批 DESC）。")
        print("验收: ffprobe 期望 codec_name=h264 / pix_fmt=yuv422p10le / 几何与下表一致 / bitrate 150M|200M。")
        print("覆盖: 每档按整槽 run 全量改 DESC（UHD25 8 条 / UHD50 12 / C4K25 3 / C4K50 12 / FHD100 12 / FHD120 4），")
        print("      命中率 100%；缓冲余量 7.4x-18.4x（帧字节 w*h*2.5 vs subA 池上界），离线门 A8/A9 已过。")
        env = 3840 * 2160 * 59.94 / 1e6   # 原厂已证明的 4:2:2 上限 497.0 MP/s
        # 顺序即剪枝顺序：低负载冒烟门 -> 非原生几何 -> 双族并存 -> 100p -> 超包络风险档
        order = ["x422_cs4k_25p", "x422_3kog_2880", "x422_cs4k_83", "x422_2kog_60p",
                 "x422_3kog_2976", "x422_3k_cs_120p", "x422_24k_og_100p",
                 "x422_2kog_120p", "x422_cs4k_240", "x422_3kog_100p"]
        wh = {"x422_cs4k_25p": (3840, 1600, 25.0), "x422_3kog_2880": (2880, 1920, 50.0),
              "x422_cs4k_83": (3840, 1440, 50.0), "x422_2kog_60p": (1920, 1280, 50.0),
              "x422_3kog_2976": (2976, 1984, 50.0), "x422_3k_cs_120p": (2880, 1152, 100.0),
              "x422_24k_og_100p": (2400, 1600, 100.0), "x422_2kog_120p": (1920, 1280, 100.0),
              "x422_cs4k_240": (3840, 1600, 50.0), "x422_3kog_100p": (2880, 1920, 100.0)}
        missing = sorted(set(x422.EXPERIMENTAL_MODES) - set(order))
        if missing:
            print("  [!] 以下 4:2:2 档未进入计划顺序: %s" % ", ".join(missing))
        for n, mode in enumerate(order, 1):
            if mode not in x422.EXPERIMENTAL_MODES:
                continue
            w, h, fps = wh[mode]
            mpps = w * h * fps / 1e6
            risk = "  <<< 超包络 %.2fx" % (mpps / env) if mpps > env else ""
            print(f"  [1B.{n}] {mode}  ({w}x{h} @{fps:.0f}p, {mpps:.1f} MP/s = {mpps/env:.2f}x{risk})")
            print(f"       USB : python -X utf8 tools/mlmode_s9_422_exp.py install {mode} --force --no-lv --port COM3")
            print(f"       SD卡: script A:\\S9_{mode.upper()}.TXT")
    except Exception as e:  # 4:2:2 模块缺失不应影响主计划输出
        print(f"\n[!] 4:2:2 计划省略: {e}")
    # ---- Round 1C: 低帧率兼容探针（同一 PAL 段，可用 SD 卡或 USB） ----
    print(
        "\n--- Round 1C · PAL · 低帧率兼容探针（可选，~5 分钟）---"
    )
    print("  目的: 验证已实测 50p 几何能否只换菜单/帧率家族降到 25p（时序可推导，固件行为需实拍）")
    print("  SD  : python -X utf8 tools/mls9txt.py build --lowfps  ->  S9_3KOG_2880_25P.TXT / S9LOWFPS.TXT")
    print("  USB : python -X utf8 tools/mlmode_s9_lowfps_exp.py install 3kog_2880_25p --force --no-lv --port COM3")
    print("  注意: 25p 必须录 >=6 秒（hfr_verify 默认 --span 100 帧）；L3(29.97p) 与 L1(25p) 是同一批 eq，可复用同一 SD 脚本")
    print("  互斥: 低帧档共用 UHD 25p DESC 与 TILE_4K_* 区，每档之间必须 restore 或扣电池 5 秒")
    # 版本指纹固定放在最后一行：真机日志抄这一行即可回溯脚本版本
    print("\n[FINGERPRINT] %s" % _fingerprint())
    return 0


def _resolve_bp(target: str) -> Dict:
    u = target.upper()
    if u in BP_BY_ID:
        return BP_BY_ID[u]
    if target in BP_BY_MODE:
        return BP_BY_MODE[target]
    raise SystemExit(f"Unknown blueprint '{target}'. Valid: {', '.join(BP_BY_ID)} or mode keys.")


def cmd_proxy(action: str, args) -> int:
    bp = _resolve_bp(args.target)
    me = _mod_of(bp["mode"])
    script = (HERE / "mlmode_s9.py") if me is m9 else (EXP_TOOLS / "mlmode_s9_hfr_exp.py")
    cmd = [sys.executable, str(script), action, bp["mode"]]
    if args.port:
        cmd.extend(["--port", args.port])
    if not args.with_lv:
        cmd.append("--no-lv")
    if action == "install" and args.dry_run:
        cmd.append("--dry-run")
    if action == "install" and getattr(args, "force", False):
        cmd.append("--force")
    print(f"=== [{bp['id']}] {action.upper()} {bp['mode']} ({bp['track']}) ===")
    print(f"  目的: {bp['role']}")
    print(f"  菜单: {me.MODES[bp['mode']]['menu']}")
    return subprocess.call(cmd)


def main() -> int:
    ap = argparse.ArgumentParser(description="DC-S9 HFR 120p/100p Experimental Blueprint Suite")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("verify", help="运行 12 项离线深度校验并生成/核对 SD 卡 .TXT")
    p.add_argument("--no-txt", action="store_true", help="跳过写入 dist_txt_card/*.TXT")
    p.set_defaults(fn=cmd_verify)

    p = sub.add_parser("plan", help="打印真机测试顺序与一键命令")
    p.set_defaults(fn=cmd_plan)

    for action in ("install", "status", "restore"):
        p = sub.add_parser(action, help=f"执行 {action}（支持 E1..E10 或 mode_key，默认 --no-lv）")
        p.add_argument("target", help="蓝图编号 E1..E10 或 mlmode_s9 模式名")
        p.add_argument("--port", default=None)
        p.add_argument("--with-lv", action="store_true")
        p.add_argument("--no-lv", action="store_false", dest="with_lv", help="禁用 LV 钩子（默认即禁用，兼容参数）")
        if action == "install":
            p.add_argument("--dry-run", action="store_true")
            p.add_argument("--force", action="store_true", help="透传引擎的 --force 安全门（真机写入必需）")
        p.set_defaults(fn=lambda a, act=action: cmd_proxy(act, a))

    args = ap.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())

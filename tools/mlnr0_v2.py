#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""mlnr0_v2.py — DC-S9 (MC8259 FW 0210) 完整 0% NR & 0% 锐化工具（Lightbulb B25 完整移植版，100% RAM-only）

对比旧版 mlnr0.py 的关键修复与补齐（全部基于分区 06 反汇编实证 + Lightbulb B25 对标）：
  1. [严重 Bug 修复] 旧版 `--profile allmax` 漏掉了 `3DNR_AlphaSel_Fix (ALPHASEL=1)`，
     导致硬件仍处于 AUTO 模式，写入 `ALPHAVAL=0x00FFFFFF` 被硬件忽略！新版强制联动 `ALPHASEL=1 + 0x00FFFFFF`。
  2. [新增 B25 关键项] `pq_3dnr` 电影模式 3DNR 权重读入口 (`0x11CB58024: and w0,w0,#0xff -> mov w0,#0`)：
     不碰 `eep_fix`（零持久风险），在任意 NR 档位将全部非零 3DNR 权重钳至最大 `0x7FF`（最弱时域融合）。
  3. [新增 B25 关键项] `IM_3DNR_Set_Spnr` (`0x11D37D110 / 0x11D37D11C`)：
     关闭 3DNR 硬件模块内部独立的双单元空间降噪（SPNR0 +0x680 / SPNR1 +0x700，原厂视频开启）。
  4. [补齐 B25 双路径防回弹] 锐化三频段与色度抑制均存在「tuning (Fr2y_IQ)」与「setup (Ctrl)」两条写路径；
     只改一条会在切模式/切照片风格时被重开。新版两条路径同时封死（共 8 处）。
  5. [补齐全部色度/边缘/肤色链路] 新增 `IM_R2Y_Ctrl_Color_NR` (+0x3400)、`IM_R2Y_Fr2y_IQ_Ctrl_SkinLpf` (+0x3300)、
     `IM_R2Y_Ctrl_Chroma_Suppress` (+0x3480 双路径)、`IM_CNR_OTF_Ctrl_C` (在线色度 NR×3)、
     `IM_CNR_OFL_Ctrl_C` (离线色度 NR×3) 及 `IM_CNR_OTF_Ctrl_Y` (在线亮度 NR)。
  6. [修正旧版错误命名] 原 `+0x2F40` 为 EdgeNR/EGSM，`+0x3100` 为 EdgeDotNoise，`+0x3214` 为 CRefEdgeAdj。

安全保证：
  - 100% RAM-only（仅修改分区 06 代码段 4 字节指令），零 EEPROM (`eep_fix`/`eep_ow`)、零 MMIO、零 Flash 写入。
  - 所有读写严格按 8 字节对齐 qword 合并执行，写入前强校验原厂字节，写入后逐字回读校验。
  - 断电/拔电池 5 秒即 100% 回归原厂。

用法：
  python 10_工具_CODE/mlnr0_v2.py selftest
  python 10_工具_CODE/mlnr0_v2.py status    [--port COM3]
  python 10_工具_CODE/mlnr0_v2.py install   [--profile full|nr|sharp|tdnr|chroma|minimal] [--port COM3]
  python 10_工具_CODE/mlnr0_v2.py restore   [--profile full|nr|sharp|tdnr|chroma|minimal] [--port COM3]
"""
import argparse
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mlprores as mp  # noqa: E402

P06_BASE = 0x11C336000
NOP_INSN = 0xD503201F

# (name, group, va_4aligned, stock_u32, patch_u32, stock_asm, patch_asm)
SITES = [
    # --- 1. 3DNR 时域降噪 (ALPHASEL=1 + ALPHAVAL=0x00FFFFFF) ---
    ("3DNR_AlphaSel_1",       "tdnr",   0x11D37BA24, 0x39400023, 0x52800023, "ldrb w3, [x1]",        "mov w3, #1"),
    ("3DNR_AlphaVal_B1_FF",   "tdnr",   0x11D37BA40, 0x39400423, 0x52801FE3, "ldrb w3, [x1, #1]",    "mov w3, #0xff"),
    ("3DNR_AlphaVal_B2_FF",   "tdnr",   0x11D37BA48, 0x39400823, 0x52801FE3, "ldrb w3, [x1, #2]",    "mov w3, #0xff"),
    ("3DNR_AlphaVal_B3_FF",   "tdnr",   0x11D37BA50, 0x39400C21, 0x52801FE1, "ldrb w1, [x1, #3]",    "mov w1, #0xff"),
    # --- 2. pq_3dnr 权重表读入口钳至最大 0x7FF (不碰 eep_fix) ---
    ("3DNR_Weight_Max",       "tdnr",   0x11CB58024, 0x12001C00, 0x52800000, "and w0, w0, #0xff",    "mov w0, #0"),
    # --- 3. 3DNR 模块内独立空间降噪 SPNR0/SPNR1 (+0x680 / +0x700) ---
    ("3DNR_SPNR0_OFF",        "tdnr",   0x11D37D110, 0x39400042, 0x52800002, "ldrb w2, [x2]",        "mov w2, #0"),
    ("3DNR_SPNR1_OFF",        "tdnr",   0x11D37D11C, 0x39400662, 0x52800002, "ldrb w2, [x19, #1]",   "mov w2, #0"),
    # --- 4. R2Y 2D 亮度 NR (+0x2F00) & 边缘平滑 EdgeNR/EGSM (+0x2F40) ---
    ("R2Y_YNR_OFF",           "nr2d",   0x11D3D9F18, 0xB92F0003, 0xB92F001F, "str w3, [x0, #0x2f00]", "str wzr, [x0, #0x2f00]"),
    ("R2Y_EdgeNR_OFF",        "nr2d",   0x11D3DA060, 0x39400023, 0x52800003, "ldrb w3, [x1]",        "mov w3, #0"),
    # --- 5. R2Y 三频段锐化 (tuning + setup 双路径全封) ---
    ("R2Y_HighEdge_Tune",     "sharp",  0x11D3DA644, 0x39400026, 0x52800006, "ldrb w6, [x1]",        "mov w6, #0"),
    ("R2Y_MedEdge_Tune",      "sharp",  0x11D3DAE54, 0x39400026, 0x52800006, "ldrb w6, [x1]",        "mov w6, #0"),
    ("R2Y_LowEdge_Tune",      "sharp",  0x11D3DB680, 0x39400025, 0x52800005, "ldrb w5, [x1]",        "mov w5, #0"),
    ("R2Y_HighEdge_Setup",    "sharp",  0x11D3DA2BC, 0x33000222, 0x121F7842, "bfxil w2, w17, #0, #1", "and w2, w2, #0xfffffffe"),
    ("R2Y_MedEdge_Setup",     "sharp",  0x11D3DAACC, 0x33000222, 0x121F7842, "bfxil w2, w17, #0, #1", "and w2, w2, #0xfffffffe"),
    ("R2Y_LowEdge_Setup",     "sharp",  0x11D3DB2E8, 0x33000122, 0x121F7842, "bfxil w2, w9, #0, #1",  "and w2, w2, #0xfffffffe"),
    # --- 6. R2Y 边缘点噪 (+0x3100) & 色度参考边缘调整 (+0x3214) ---
    ("R2Y_EdgeDotNoise_OFF",  "sharp",  0x11D3DB9E8, 0xB9310003, 0xB931001F, "str w3, [x0, #0x3100]", "str wzr, [x0, #0x3100]"),
    ("R2Y_CRefEdgeAdj_OFF",   "sharp",  0x11D3DBEFC, 0xB9321402, 0xB932141F, "str w2, [x0, #0x3214]", "str wzr, [x0, #0x3214]"),
    # --- 7. R2Y 肤色平滑 (+0x3300) & R2Y 色度平滑/Color_NR (+0x3400) ---
    ("R2Y_SkinLPF_OFF",       "chroma", 0x11D3DFF74, 0xB9330002, 0xB933001F, "str w2, [x0, #0x3300]", "str wzr, [x0, #0x3300]"),
    ("R2Y_ColorNR_OFF",       "chroma", 0x11D3DC204, 0xB9340002, 0xB934001F, "str w2, [x0, #0x3400]", "str wzr, [x0, #0x3400]"),
    # --- 8. R2Y 暗部/高光色度抑制 CSYCTL (+0x3480, tuning + setup 双路径) ---
    ("R2Y_ChromaSupp_Tune",   "chroma", 0x11D3DC6C8, 0x33000062, NOP_INSN,   "bfxil w2, w3, #0, #1", "nop"),
    ("R2Y_ChromaSupp_Setup",  "chroma", 0x11D3DC4BC, 0x33000047, 0x121F78E7, "bfxil w7, w2, #0, #1", "and w7, w7, #0xfffffffe"),
    # --- 9. CNR 在线 (OTF) + 离线 (OFL) 色度 NR ×6 + 在线亮度 NR ×1 ---
    ("CNR_OTF_C_0_OFF",       "chroma", 0x11D385228, 0x33000002, NOP_INSN,   "bfxil w2, w0, #0, #1", "nop"),
    ("CNR_OTF_C_1_OFF",       "chroma", 0x11D385244, 0x33000062, NOP_INSN,   "bfxil w2, w3, #0, #1", "nop"),
    ("CNR_OTF_C_2_OFF",       "chroma", 0x11D385254, 0x33000062, NOP_INSN,   "bfxil w2, w3, #0, #1", "nop"),
    ("CNR_OFL_C_0_OFF",       "chroma", 0x11D384E94, 0x33000003, NOP_INSN,   "bfxil w3, w0, #0, #1", "nop"),
    ("CNR_OFL_C_1_OFF",       "chroma", 0x11D384EB8, 0x33000062, NOP_INSN,   "bfxil w2, w3, #0, #1", "nop"),
    ("CNR_OFL_C_2_OFF",       "chroma", 0x11D384EC8, 0x33000062, NOP_INSN,   "bfxil w2, w3, #0, #1", "nop"),
    ("CNR_OTF_Y_0_OFF",       "nr2d",   0x11D385704, 0x33000062, NOP_INSN,   "bfxil w2, w3, #0, #1", "nop"),
]

PROFILES = {
    "full":    {"tdnr", "nr2d", "sharp", "chroma"},
    "nr":      {"tdnr", "nr2d", "chroma"},
    "sharp":   {"sharp"},
    "tdnr":    {"tdnr"},
    "chroma":  {"chroma"},
    "minimal": {"tdnr", "nr2d"},
}


def _load_p06():
    import fw_locate as _fwl
    p06_path = str(_fwl.require_partition("p06"))
    with open(p06_path, "rb") as f:
        return p06_path, f.read()


def _select_sites(profile):
    grps = PROFILES[profile]
    return [s for s in SITES if s[1] in grps]


def _build_qword_plan(sites, p06):
    """Merge 4-byte code patches into 8-byte aligned qword writes (preserving untouched halves)."""
    by_qva = {}
    for name, grp, va, stk_w, pat_w, s_asm, p_asm in sites:
        assert va % 4 == 0, f"unaligned VA 0x{va:x}"
        qva = va & ~7
        hi = 1 if (va & 4) else 0
        if qva not in by_qva:
            raw_q = struct.unpack_from("<Q", p06, qva - P06_BASE)[0]
            by_qva[qva] = [raw_q, raw_q, []]
        cur_stk, cur_pat, names = by_qva[qva]
        # Verify stock half matches P06 binary
        actual_w = (cur_stk >> (32 * hi)) & 0xFFFFFFFF
        assert actual_w == stk_w, f"{name} @0x{va:x}: P06 has 0x{actual_w:08x}, expected 0x{stk_w:08x}"
        mask = 0xFFFFFFFF << (32 * hi)
        cur_pat = (cur_pat & ~mask) | ((pat_w & 0xFFFFFFFF) << (32 * hi))
        names.append(f"{name}({grp})")
        by_qva[qva] = [cur_stk, cur_pat, names]
    return sorted(by_qva.items())


def cmd_selftest(args):
    from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
    md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    p06_path, p06 = _load_p06()
    seen_vas = set()
    for name, grp, va, stk_w, pat_w, s_asm, p_asm in SITES:
        assert va not in seen_vas, f"duplicate VA 0x{va:x}"
        seen_vas.add(va)
        off = va - P06_BASE
        raw_w = struct.unpack_from("<I", p06, off)[0]
        assert raw_w == stk_w, f"{name} @0x{va:x}: P06=0x{raw_w:08x} != 0x{stk_w:08x}"
        o_ins = list(md.disasm(struct.pack("<I", stk_w), va))
        p_ins = list(md.disasm(struct.pack("<I", pat_w), va))
        assert len(o_ins) == 1 and len(p_ins) == 1, f"{name}: disasm failed"
        o_txt = f"{o_ins[0].mnemonic} {o_ins[0].op_str}".strip()
        p_txt = f"{p_ins[0].mnemonic} {p_ins[0].op_str}".strip()
        assert o_txt == s_asm, f"{name}: stock asm {o_txt!r} != {s_asm!r}"
        assert p_txt == p_asm, f"{name}: patch asm {p_txt!r} != {p_asm!r}"
        print(f"  [OK] {name:22s} [{grp:6s}] @0x{va:x}: {o_txt:24s} -> {p_txt}")

    qplan = _build_qword_plan(SITES, p06)
    print(f"SELFTEST PASS! ({len(SITES)}/{len(SITES)} insns across {len(qplan)} aligned qwords verified against {os.path.basename(p06_path)})")
    return 0


def _check_camera(c, port):
    mp._cmd(c, "", 0.4)
    ver = mp._cmd(c, "version", 0.8)
    if "DC-S9" not in ver or "0210" not in ver:
        raise RuntimeError(f"Camera identity check failed on {port}: {ver!r}")


def cmd_status(args):
    _, p06 = _load_p06()
    qplan = _build_qword_plan(SITES, p06)
    c, port = mp._open_console(args.port)
    try:
        _check_camera(c, port)
        n_pat = n_stk = n_oth = 0
        for qva, (stk_q, pat_q, names) in qplan:
            cur_q = struct.unpack("<Q", mp._dq_bytes(c, qva, 8))[0]
            if cur_q == pat_q:
                st = "PATCHED"; n_pat += 1
            elif cur_q == stk_q:
                st = "STOCK"; n_stk += 1
            else:
                st = "OTHER"; n_oth += 1
            print(f"  0x{qva:x} = 0x{cur_q:016x} [{st:7s}]  {', '.join(names)}")
        print(f"Summary ({port}): PATCHED={n_pat} STOCK={n_stk} OTHER={n_oth} (total {len(qplan)} qwords / {len(SITES)} insns)")
    finally:
        c.close()
    return 0


def cmd_install(args):
    _, p06 = _load_p06()
    sites = _select_sites(args.profile)
    qplan = _build_qword_plan(sites, p06)
    c, port = mp._open_console(args.port)
    try:
        _check_camera(c, port)
        # Strict preflight: verify every target qword is either STOCK or already PATCHED
        live = []
        for item in qplan:
            qva, (stk_q, pat_q, names) = item
            cur_q = struct.unpack("<Q", mp._dq_bytes(c, qva, 8))[0]
            if cur_q not in (stk_q, pat_q):
                raise RuntimeError(f"Preflight mismatch @0x{qva:x} ({names}): live=0x{cur_q:016x}, stock=0x{stk_q:016x}")
            live.append((qva, stk_q, pat_q, names, cur_q))

        written = 0
        for qva, stk_q, pat_q, names, cur_q in live:
            if cur_q == pat_q:
                print(f"  [SKIP] 0x{qva:x} already PATCHED ({', '.join(names)})")
                continue
            mp._eq_bytes(c, qva, struct.pack("<Q", pat_q))
            rb = struct.unpack("<Q", mp._dq_bytes(c, qva, 8))[0]
            if rb != pat_q:
                raise RuntimeError(f"Readback mismatch @0x{qva:x}: 0x{rb:016x} != 0x{pat_q:016x}")
            print(f"  [SET ] 0x{qva:x} -> 0x{pat_q:016x} ({', '.join(names)})")
            written += 1

        print(f"[{port}] mlnr0_v2 profile='{args.profile}' INSTALLED & VERIFIED ({written} written, {len(sites)} insns, 100% RAM-only).")
        print("TIP: Switch Photo Style or Movie Mode once so ISP setup+tuning functions re-execute with 0% NR/Sharpness!")
    finally:
        c.close()
    return 0


def cmd_restore(args):
    _, p06 = _load_p06()
    sites = _select_sites(args.profile)
    qplan = _build_qword_plan(sites, p06)
    c, port = mp._open_console(args.port)
    try:
        _check_camera(c, port)
        restored = 0
        for qva, (stk_q, pat_q, names) in qplan:
            cur_q = struct.unpack("<Q", mp._dq_bytes(c, qva, 8))[0]
            if cur_q == stk_q:
                continue
            mp._eq_bytes(c, qva, struct.pack("<Q", stk_q))
            rb = struct.unpack("<Q", mp._dq_bytes(c, qva, 8))[0]
            if rb != stk_q:
                raise RuntimeError(f"Restore mismatch @0x{qva:x}: 0x{rb:016x} != 0x{stk_q:016x}")
            print(f"  [REST] 0x{qva:x} -> STOCK ({', '.join(names)})")
            restored += 1
        print(f"[{port}] mlnr0_v2 profile='{args.profile}' RESTORED TO STOCK ({restored} qwords restored).")
    finally:
        c.close()
    return 0


def main():
    ap = argparse.ArgumentParser(description="DC-S9 FW0210 Complete 0% NR & 0% Sharpness (Lightbulb B25 Port)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("selftest"); p.set_defaults(fn=cmd_selftest)
    p = sub.add_parser("status"); p.add_argument("--port", default=None); p.set_defaults(fn=cmd_status)
    p = sub.add_parser("install")
    p.add_argument("--port", default=None)
    p.add_argument("--profile", choices=sorted(PROFILES), default="full")
    p.set_defaults(fn=cmd_install)
    p = sub.add_parser("restore")
    p.add_argument("--port", default=None)
    p.add_argument("--profile", choices=sorted(PROFILES), default="full")
    p.set_defaults(fn=cmd_restore)
    args = ap.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())

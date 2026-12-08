#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""mlmode_s9_lowfps_exp.py — 【探索版·未实测】低帧率兼容性探针（3 档）

目的：验证「某个已实测的高帧率模式，能否只改菜单制式/帧率家族就降帧复用」。
判据（见 tools/fps_compat_check.py）：时序层 fps=96e6/(hmax*vmax) 可推导、
负载层降帧单调下降必过；真正的未知只在固件行为层（菜单槽->DESC 映射、crop 分支、
DESC 家族切换）。

关键事实：manifest 里 cs4k_240(50p) 与 cs4k_25p(25p) 已双双 PASS —— UHD/DESC 原生
路径的「50p⟺25p 同几何兼容」其实已经有实证。本组把这条证据外推到目前只有 50p 变体
的 3K OG / 2K OG 几何上，用同一个已验证的 _build_3kog 结构，仅换 DESC 家族 + 菜单帧率：
  * 3kog_2880_25p : 3K OG 2880x1920 @ 25p  (母档 3kog_2880 @50p VERIFIED)
  * 2kog_60p_25p  : 2K OG 1920x1280 @ 25p  (母档 2kog_60p  @50p VERIFIED)
  * 3kog_2880_29p : 3K OG 2880x1920 @ 29.97p (母档 3kog_2880 @50p VERIFIED, NTSC 下一档)

时序是原生的（drv=0x08 = 3052x2034 12-bit 2x2，固件自带 23.98..59.94p 全部档），
所以本组【不合成时序块】，只改 LUT->0x08 / crop 3:2 / UHD dim / DESC 家族 / TILE。
100% RAM-only，扣电池 5 秒复原。

用法：
  python -X utf8 tools/mlmode_s9_lowfps_exp.py list
  python -X utf8 tools/mlmode_s9_lowfps_exp.py selftest      # 离线编译校验（需 P06_PATH/P09_PATH）
  python -X utf8 tools/mlmode_s9_lowfps_exp.py install <mode> --force --port COM3
  python -X utf8 tools/mlmode_s9_lowfps_exp.py restore <mode> --port COM3
  # SD 卡：python -X utf8 tools/mls9txt.py build --lowfps -> archive/sd_activation/dist_txt_card/S9LOWFPS.TXT
"""
import argparse
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mlmode_s9 as M  # noqa: E402
import mlprores as mp  # noqa: E402


def _build_3kog_family(w: int, h: int, w0: int, w1: int, with_lv: bool, descs):
    """与 M._build_3kog 同构，但 DESC 家族由调用方指定（fps 家族随菜单走）。"""
    ops = []
    # Layer 1: APS-C 4K LUT 槽 -> 0x08 (3052x2034 12-bit 2x2, 原生 23.98..59.94p)
    for slot in M.LUT_SLOTS_APSC_4K60:
        ops.append(("u32", M.LUT_DRV_BASE + slot * 4, M.DRV_3K_OG_12B, M.DRV_APSC_4K60))
    # Layer 2: ISP Crop -> Full-Frame 3:2 (5952x3968)
    ops.extend(M._crop_ops(M.ISP_CROP_3KOG_APSC_VAS + M.ISP_CROP_FF_16_9_VAS, 5952, 3968))
    # Layer 3: P06 UHD dim/scaler 6 站点 + P09 VCL
    ops.extend(M._uhd4k_code_ops(w, h, lv_w=1620, lv_h=1080))
    # Layer 4: 指定 fps 家族的 UHD DESC + 全 4 种 TILE（TILE 与 fps 无关，跨家族共享）
    ops.extend(M._desc_ops(descs, w, h))
    ops.extend(M._tile2_ops(M.TILE_4K_2T_4R, w, h, w0, w1, scr_cols=M.SCR_4K_COLS_VA, scr_rows4=M.SCR_4K_ROWS4_VA))
    ops.extend(M._tile1_2sl_ops(M.TILE_4K_1T_8R, w, h, M.SCR_4K_ROWS8_VA, n_rows=8))
    ops.extend(M._tile1_3sl_ops(M.TILE_4K_1T_6R, w, h, M.SCR_4K_ROWS6_VA))
    ops.extend(M._tile1_1sl_ops(M.TILE_4K_1T_4R, w, h, 4, M.SCR_4K_ROWS4_VA))
    # Layer 5: True 3:2 Live View
    if with_lv:
        ops.extend(M._lv_aspect_ops(3, 2, route_3_2=True))
    return ops


MODES = {
    "3kog_2880_25p": {
        "title": "[LOWFPS-L1] 3K Open Gate 2880x1920 @ 25p (母档 3kog_2880@50p 降帧; drv=0x08 原生 25p; UHD 25p DESC 家族)",
        "menu":  "MOV · 4K (3840x2160) 25p / 24p / 29.97p 10-bit HEVC 4:2:0 (PAL 25p; E-Stab OFF)",
        "build": lambda lv: _build_3kog_family(2880, 1920, 1440, 1440, lv, M.UHD4K_24_25_30P_DESCS),
    },
    "2kog_60p_25p": {
        "title": "[LOWFPS-L2] 2K Open Gate 1920x1280 @ 25p (母档 2kog_60p@50p 降帧; drv=0x08 原生 25p)",
        "menu":  "MOV · 4K (3840x2160) 25p / 24p / 29.97p 10-bit HEVC 4:2:0 (PAL 25p; E-Stab OFF)",
        "build": lambda lv: _build_3kog_family(1920, 1280, 960, 960, lv, M.UHD4K_24_25_30P_DESCS),
    },
    "3kog_2880_29p": {
        "title": "[LOWFPS-L3] 3K Open Gate 2880x1920 @ 29.97p (母档 3kog_2880@50p 降帧; drv=0x08 原生 29.97p; NTSC 下一档)",
        "menu":  "MOV · 4K (3840x2160) 25p / 24p / 29.97p 10-bit HEVC 4:2:0 (NTSC 29.97p; E-Stab OFF)",
        "build": lambda lv: _build_3kog_family(2880, 1920, 1440, 1440, lv, M.UHD4K_24_25_30P_DESCS),
    },
}


def _selftest() -> int:
    ok = 0
    fail = 0
    for key in MODES:
        try:
            ops = MODES[key]["build"](lv=False)
            p06_path, p06, p09_path, p09 = M._load_bins()
            q = M._compile_qwords(ops, p06, p09)
            nz = sum(1 for _qva, s, p, _scr in q if s != p)
            print("PASS %-16s ops=%3d qwords=%3d changed=%3d" % (key, len(ops), len(q), nz))
            ok += 1
        except Exception as e:
            print("FAIL %-16s %s: %s" % (key, type(e).__name__, e))
            fail += 1
    print("\nSELFTEST %s (%d pass, %d fail)" % ("PASS" if fail == 0 else "FAIL", ok, fail))
    return 0 if fail == 0 else 1


def _qwords(mode: str, with_lv: bool = False):
    _, p06, _, p09 = M._load_bins()
    return M._compile_qwords(MODES[mode]["build"](with_lv), p06, p09)


def cmd_install(args) -> int:
    info = MODES[args.mode]
    qwords = _qwords(args.mode, args.with_lv)
    if args.dry_run:
        print("[DRY-RUN] %s: %d qwords (%s)" % (args.mode, len(qwords), info["title"]))
        return 0
    print("!!! 【探索版 未实测】%s" % info["title"])
    print("!!! 预期失败模式：切到 4K 25p 后取景不变（LUT 槽未被命中）/ 黑屏 / 停录。")
    if not args.force:
        print("!!! 确认要上机请加 --force: python -X utf8 tools/mlmode_s9_lowfps_exp.py "
              "install %s --force --port COM3" % args.mode)
        return 2
    c, port = mp._open_console(args.port)
    try:
        M._check_camera(c, port)
        for qva, stk, pat, is_scr in qwords:
            if is_scr:
                continue
            cur = struct.unpack("<Q", mp._dq_bytes(c, qva, 8))[0]
            if cur not in (stk, pat):
                raise RuntimeError("Preflight mismatch @0x%x live=0x%016x stock=0x%016x "
                                   "—— 先 restore 前一档或扣电池" % (qva, cur, stk))
        for qva, _stk, pat, _scr in qwords:
            mp._eq_bytes(c, qva, struct.pack("<Q", pat))
        probe = [q for q in qwords if not q[3]][::16] + [q for q in qwords if q[3]]
        bad = []
        for qva, _stk, pat, _scr in probe:
            rb = struct.unpack("<Q", mp._dq_bytes(c, qva, 8))[0]
            if rb != pat:
                bad.append((qva, rb, pat))
        if bad:
            raise RuntimeError("Readback mismatch %d/%d @0x%x live=0x%016x expect=0x%016x "
                               "—— USB 疑似失步，restore 或扣电池" % (len(bad), len(probe),
                                                                  bad[0][0], bad[0][1], bad[0][2]))
        print("[%s] %s installed: %d qwords, readback %d OK (Live View %s)."
              % (port, args.mode, len(qwords), len(probe),
                 "ON(--with-lv)" if args.with_lv else "OFF(默认)"))
        print("      现在把机内画面模式切到: %s" % info["menu"])
        return 0
    finally:
        try:
            c.close()
        except Exception:
            pass


def cmd_restore(args) -> int:
    qwords = _qwords(args.mode, args.with_lv)
    c, port = mp._open_console(args.port)
    try:
        M._check_camera(c, port)
        n = 0
        for qva, stk, _pat, is_scr in reversed(qwords):
            if is_scr:
                continue
            cur = struct.unpack("<Q", mp._dq_bytes(c, qva, 8))[0]
            if cur != stk:
                mp._eq_bytes(c, qva, struct.pack("<Q", stk))
                if struct.unpack("<Q", mp._dq_bytes(c, qva, 8))[0] != stk:
                    raise RuntimeError("Restore mismatch @0x%x" % qva)
                n += 1
        cleared = 0
        for qva, _stk, pat, is_scr in reversed(qwords):
            if is_scr and pat != 0:
                mp._eq_bytes(c, qva, struct.pack("<Q", 0))
                cleared += 1
        print("[%s] %s RESTORED TO STOCK (%d qwords, %d scratch zeroed)."
              % (port, args.mode, n, cleared))
        return 0
    finally:
        try:
            c.close()
        except Exception:
            pass


def cmd_status(args) -> int:
    info = MODES[args.mode]
    print("%-16s %s" % (args.mode, info["title"]))
    print("  菜单 : %s" % info["menu"])
    print("  切档 : 先跑 restore，再 install 下一档（共用 UHD 25p DESC 与 TILE_4K_* 区）")
    print("  验收 : ffprobe avg_frame_rate / 唯一帧 / 停录状态；几何见 title")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="[EXP-LOWFPS] 低帧率兼容性探针 (未实测)")
    sub = ap.add_subparsers(dest="cmd")
    for name in ("list", "selftest"):
        sp = sub.add_parser(name)
    for name in ("install", "restore", "status"):
        sp = sub.add_parser(name)
        sp.add_argument("mode", choices=sorted(MODES))
        sp.add_argument("--port", default=None)
        sp.add_argument("--with-lv", action="store_true",
                        help="opt-in True Live View（默认关闭，热写会 USB-CDC 掉线）")
        if name == "install":
            sp.add_argument("--force", action="store_true")
            sp.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    if args.cmd in (None, "list"):
        for k, v in MODES.items():
            print("%-16s %s" % (k, v["title"]))
            print("                 menu: %s" % v["menu"])
        return 0
    if args.cmd == "selftest":
        return _selftest()
    return {"install": cmd_install, "restore": cmd_restore, "status": cmd_status}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())

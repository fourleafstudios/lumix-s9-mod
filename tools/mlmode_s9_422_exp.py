#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""[探索版 / 未实测] mlmode_s9_422_exp.py -- H.264 10-bit 4:2:2 编码路径试验引擎

与 tools/mlmode_s9.py 并列、独立维护，互不影响：
  - 复用全部已实测的前 5 层（传感器 LUT / ISP 裁切 / P06 几何 MOVZ / P09 VCL / Live View）
  - Layer 4 换成 H.264 10-bit 4:2:2 的 DESC 行（u5=0，单切片，不参与 HEVC TILE 表）
  - 只做几何（w/h/s0/s1/mbs/stride），不碰码率与容器头

!!! 本文件全部档位均为【探索版 · 未实测】：仅做过离线编译与 --dry-run，
!!! 未在任何真机上拍过片。禁止当作已验证档位使用。

预期失败模式：取景冻死（水平仪仍在动）/ 按录即锁 / 绿边 / 录 1-3 秒停录。
复原：扣电池 5 秒（100% 回到原厂），再 mlmood.py install <stage> 重新武装。

用法：
  python tools/mlmode_s9_422_exp.py list
  python tools/mlmode_s9_422_exp.py install <mode> --dry-run
  python tools/mlmode_s9_422_exp.py install <mode> --port COM3 --force
"""
import argparse
import os
import struct
import sys
from typing import List, Optional, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mlprores as mp            # noqa: E402
import mlmode_s9 as base        # noqa: E402

P06_BASE = base.P06_BASE
P09_BASE = base.P09_BASE

# === H.264 10-bit 4:2:2 DESC 行（u5=0；单切片 sl=1） ===
# 与原厂 4:2:2 条目同址同构 0x60B：
#   +0x04 = width, +0x08 = height, +0x40 = slice0_mb_rows(=h/16), +0x48 = s1, +0x4C = mbs
#   +0x44 = stride（H.264 硬件编码器读取；HEVC 路径不使用，故原 mlmode_s9.py 未写）
UHD4K_25P_422_DESCS = [(0x11D55D620, 1)]   # 3840x2160 25p   H.264 4:2:2 150M LongGOP  <- S3
UHD4K_30P_422_DESCS = [(0x11D55D8A0, 1)]   # 3840x2160 29.97p H.264 4:2:2 150M LongGOP
UHD4K_50P_422_DESCS = [(0x11D55FB40, 1)]   # 3840x2160 50p   H.264 4:2:2 200M LongGOP  <- S4/S6/S7/S13
UHD4K_60P_422_DESCS = [(0x11D55FDC0, 1)]   # 3840x2160 59.94p H.264 4:2:2 200M LongGOP
C4K_25P_422_DESCS   = [(0x11D5634A0, 1)]   # 4096x2160 25p   H.264 4:2:2 150M LongGOP  <- S3 C4K
C4K_50P_422_DESCS   = [(0x11D564040, 1)]   # 4096x2160 50p   H.264 4:2:2 200M LongGOP  <- S4/S5 C4K
FHD_100P_422_DESCS  = [(0x11D550AE0, 1)]   # 1920x1080 100p  H.264 4:2:2 150M LongGOP  <- S11/S12
FHD_120P_422_DESCS  = [(0x11D5509C0, 1)]   # 1920x1080 120p  H.264 4:2:2 150M LongGOP  <- S8/S9/S10


def _hlen(w: int, h: int) -> bool:
    """H.264 16x16 宏块对齐：w 必须是 16 的倍数。"""
    return w % 16 == 0


def _desc422_ops(descs: List[Tuple[int, int]], w: int, h: int,
                 stride: Optional[int] = None):
    """H.264 4:2:2 单切片 DESC 几何写入。

    s0 = 宏块行数 ceil(h/16)；s1 = 0；mbs = 0（单切片由 s0 决定）。
    stride 默认对齐到 64（2880/3840/4096/1920 天然满足；2976 只到 32，属风险项）。
    """
    if not _hlen(w, h):
        raise ValueError("H.264 422: width %d is not 16-aligned" % w)
    mb_h = (h + 15) >> 4
    st = stride if stride else ((w + 63) // 64) * 64
    out = []
    for dva, _sl in descs:
        out.extend([
            ("u32", dva + 0x04, w, None),
            ("u32", dva + 0x08, h, None),
            ("u32", dva + 0x40, mb_h, None),
            ("u32", dva + 0x48, 0, None),
            ("u32", dva + 0x4C, 0, None),
            ("u32", dva + 0x44, st, None),
        ])
    return out


def _strip_hevc_tiles(ops):
    """丢弃 HEVC TILE 表族 qword（本试验只验证 4:2:2 编码路径，不改 HEVC 结构）。"""
    keep = []
    for op in ops:
        va = op[1]
        if isinstance(va, int) and 0x11D62F000 <= va <= 0x11D640000:
            continue
        keep.append(op)
    return keep


def _build_shared_layer(ops, descs422, w, h, stride=None):
    out = _strip_hevc_tiles(ops)
    out.extend(_desc422_ops(descs422, w, h, stride))
    return out


def _u_build_3kog422(w, h, w0, w1, lv, descs=None):
    ops = base._build_3kog(w, h, w0, w1, lv)
    return _build_shared_layer(ops, descs or UHD4K_50P_422_DESCS, w, h)


def _u_build_cs4k422(crop_uhd, crop_c4k, h_uhd, h_c4k, lv_h, asp_uhd, asp_c4k,
                     high_fps, lv):
    ops = base._build_cs4k(crop_uhd, crop_c4k, h_uhd, h_c4k, lv_h,
                           asp_uhd, asp_c4k, high_fps, lv)
    if high_fps:
        descs = UHD4K_50P_422_DESCS + C4K_50P_422_DESCS
    else:
        descs = UHD4K_25P_422_DESCS + C4K_25P_422_DESCS
    return _build_shared_layer(ops, descs, 3840, h_uhd)


def _u_build_fhd_hfr422(w, h, lv, crop_wh, lv_asp, route_xpan, is_pal100):
    ops = base._build_fhd_hfr_og(base.DRV_FHD_HFR_22, w, h, None, None, None, lv,
                                 crop_wh=crop_wh, lv_asp=lv_asp,
                                 route_xpan=route_xpan)
    descs = FHD_100P_422_DESCS if is_pal100 else FHD_120P_422_DESCS
    return _build_shared_layer(ops, descs, w, h)


EXPERIMENTAL_MODES = {
    # ---- 高优先级：S3 / S4 / S5（像素率 123-369 MP/s，全在原厂 4K60 4:2:2 包络内） ----
    "x422_cs4k_25p": {
        "src": "S3_cs4k_25p",
        "title": "[EXP] 4K CinemaScope 25p -> H.264 10-bit 4:2:2 150M",
        "menu":  "MOV / 4K-C4K 25p 10-bit H.264 4:2:2 150M (探索版，未实测)",
        "build": lambda lv: _u_build_cs4k422((5536, 2304), (5456, 2304), 1600, 1728,
                                             800, (12, 5), (64, 27), False, lv),
    },
    "x422_cs4k_240": {
        "src": "S4_cs4k_240",
        "title": "[EXP] 4K CinemaScope 50p -> H.264 10-bit 4:2:2 200M",
        "menu":  "MOV / 4K-C4K 50p 10-bit H.264 4:2:2 200M (探索版，未实测)",
        "build": lambda lv: _u_build_cs4k422((5536, 2304), (5456, 2304), 1600, 1728,
                                             800, (12, 5), (64, 27), True, lv),
    },
    "x422_cs4k_83": {
        "src": "S5_cs4k_83",
        "title": "[EXP] 4K XPan 8:3 50p -> H.264 10-bit 4:2:2 200M",
        "menu":  "MOV / 4K-C4K 50p 10-bit H.264 4:2:2 200M (探索版，未实测)",
        "build": lambda lv: _u_build_cs4k422((5952, 2232), (5952, 2232), 1440, 1536,
                                             720, (8, 3), (8, 3), True, lv),
    },
    # ---- 中优先级：S6 / S7 / S13 ----
    "x422_3kog_2880": {
        "src": "S6_3kog_2880",
        "title": "[EXP] 3K Open Gate 2880x1920 50p -> H.264 10-bit 4:2:2 200M",
        "menu":  "MOV / 4K (3840x2160) 50p 10-bit H.264 4:2:2 200M (探索版，未实测)",
        "build": lambda lv: _u_build_3kog422(2880, 1920, 1440, 1440, lv),
    },
    "x422_3kog_2976": {
        "src": "S7_3kog_2976",
        "title": "[EXP][RISK] 3K Open Gate 2976x1984 50p -> H.264 4:2:2 (2976 非 64 对齐)",
        "menu":  "MOV / 4K (3840x2160) 50p 10-bit H.264 4:2:2 200M (探索版，未实测)",
        "build": lambda lv: _u_build_3kog422(2976, 1984, 1536, 1440, lv),
    },
    "x422_2kog_60p": {
        "src": "S13_2kog_60p",
        "title": "[EXP] 2K Open Gate 1920x1280 50p -> H.264 10-bit 4:2:2 200M",
        "menu":  "MOV / 4K (3840x2160) 50p 10-bit H.264 4:2:2 200M (探索版，未实测)",
        "build": lambda lv: _u_build_3kog422(1920, 1280, 960, 960, lv),
    },
    # ---- 中低优先级：S8-S12（4:2:2 多 +33% 裸带宽，S12 已贴单核上限） ----
    "x422_2kog_120p": {
        "src": "S8_2kog_120p",
        "title": "[EXP] 2K Open Gate 1920x1280 100p -> H.264 10-bit 4:2:2 150M",
        "menu":  "MOV / FHD 100.00p 10-bit H.264 4:2:2 150M (探索版，未实测)",
        "build": lambda lv: _u_build_fhd_hfr422(1920, 1280, lv, (5952, 3968), (3, 2), False, True),
    },
    "x422_3k_cs_120p": {
        "src": "S9_3k_cs_120p",
        "title": "[EXP] 3K CinemaScope 2880x1152 100p -> H.264 4:2:2 150M",
        "menu":  "MOV / FHD 100.00p 10-bit H.264 4:2:2 150M (探索版，未实测)",
        "build": lambda lv: _u_build_fhd_hfr422(2880, 1152, lv, (5760, 2304), (5, 2), True, True),
    },
    "x422_24k_og_100p": {
        "src": "S11_24k_og_100p",
        "title": "[EXP] 2.4K Open Gate 2400x1600 100p -> H.264 4:2:2 150M",
        "menu":  "MOV / FHD 100.00p 10-bit H.264 4:2:2 150M (探索版，未实测)",
        "build": lambda lv: _u_build_fhd_hfr422(2400, 1600, lv, (5952, 3968), (3, 2), False, True),
    },
    "x422_3kog_100p": {
        "src": "S12_3kog_100p",
        "title": "[EXP][HIGH-RISK] 3K Open Gate 2880x1920 100p -> H.264 4:2:2 (553 MP/s)",
        "menu":  "MOV / FHD 100.00p 10-bit H.264 4:2:2 150M (探索版，未实测)",
        "build": lambda lv: _u_build_fhd_hfr422(2880, 1920, lv, (5952, 3968), (3, 2), False, True),
    },
}


def cmd_list(args):
    print("=== [探索版 未实测] 4:2:2 试验档位清单 (%d 个) ===" % len(EXPERIMENTAL_MODES))
    print("    [!] 以下全部未在任何真机拍过片，禁止当作已验证档位使用。")
    for mid, info in EXPERIMENTAL_MODES.items():
        print("")
        print("  [%s] (来源 %s)" % (mid, info["src"]))
        print("      说明: %s" % info["title"])
        print("      菜单: %s" % info["menu"])
    return 0


def cmd_install(args):
    _, p06, _, p09 = base._load_bins()
    info = EXPERIMENTAL_MODES[args.mode]
    ops = info["build"](not args.no_lv)
    qwords = base._compile_qwords(ops, p06, p09)
    if args.dry_run:
        print("[DRY-RUN][EXP-422] %s (%s): %d qwords ready." % (args.mode, info["title"], len(qwords)))
        for qva, stk, pat, is_scr in qwords:
            tag = "SCR" if is_scr else ("P09" if qva >= P09_BASE else "P06")
            print("  [%s] 0x%x: 0x%016x -> 0x%016x" % (tag, qva, stk, pat))
        return 0
    print("!!! 这是【探索版 未实测】档位：%s" % args.mode)
    print("!!! 预期失败模式：取景冻死 / 按录即锁 / 绿边 / 停录。复原=扣电池 5 秒。")
    if not args.force:
        print("!!! 如确认要在真机上试，请加 --force 重跑。")
        return 2
    c, port = mp._open_console(args.port)
    try:
        base._check_camera(c, port)
        n_fw = sum(1 for x in qwords if not x[3])
        print("[%s] Preflight verifying %d FW qwords for EXP '%s'..." % (port, n_fw, args.mode))
        for qva, stk, pat, is_scr in qwords:
            if is_scr:
                continue
            cur = struct.unpack("<Q", mp._dq_bytes(c, qva, 8))[0]
            if cur not in (stk, pat):
                raise RuntimeError("Preflight mismatch @0x%x: live=0x%016x, stock=0x%016x. "
                                   "Restore other mode first!" % (qva, cur, stk))
        written = 0
        for qva, stk, pat, is_scr in qwords:
            mp._eq_bytes(c, qva, struct.pack("<Q", pat))
            written += 1
        print("[%s] EXP install done: %d/%d qwords written (Live View %s)."
              % (port, written, len(qwords), "OFF(--no-lv)" if args.no_lv else "ON"))
        print("!!! 现在切机内菜单到 H.264 4:2:2 150M/200M 条目并切回来一次，观察取景是否冻结。")
        return 0
    finally:
        try:
            c.close()
        except Exception:
            pass


def main():
    ap = argparse.ArgumentParser(
        description="[EXP-422] H.264 10-bit 4:2:2 experimental engine (UNTESTED)")
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("list"); p.set_defaults(fn=cmd_list)
    p = sub.add_parser("install")
    p.add_argument("mode")
    p.add_argument("--port", default=None)
    p.add_argument("--no-lv", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_install)
    args = ap.parse_args()
    if not getattr(args, "fn", None):
        ap.print_help()
        return 1
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())

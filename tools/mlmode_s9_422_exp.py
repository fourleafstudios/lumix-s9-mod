#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""[探索版 / 未实测] mlmode_s9_422_exp.py -- H.264 10-bit 4:2:2 编码路径试验引擎

与 tools/mlmode_s9.py 并列、独立维护，互不影响：
  - 复用全部已实测的前 5 层（传感器 LUT / ISP 裁切 / P06 几何 MOVZ / P09 VCL / Live View）
  - Layer 4 换成 H.264 10-bit 4:2:2 的 DESC 行（u5=0，单切片，不参与 HEVC TILE 表）
  - 只做几何（w/h/s0/s1/mbs/stride），不碰码率与容器头

!!! 除 VERIFIED_422_MODES 中列出的档位外，本文件其余档位均为【探索版 · 未实测】：
!!! 仅做过离线编译与 --dry-run，未在任何真机上拍过片。禁止当作已验证档位使用。
!!!
!!! 已验证档位（真机实拍通过，见 VERIFIED_422_MODES）：
!!!   x422_4k_5994p  3840x2160 @59.94p H.264 High 4:2:2 yuv422p10le 190.5 Mbps
!!!     P1057925.MOV 540 帧 / 9.0s，OTHER 0（编码器全盘接受），起停正常，零纵横失真。

预期失败模式：取景冻死（水平仪仍在动）/ 按录即锁 / 绿边 / 录 1-3 秒停录。
复原：扣电池 5 秒（100% 回到原厂），再 mlmood.py install <stage> 重新武装。

用法：
  python tools/mlmode_s9_422_exp.py list
  python tools/mlmode_s9_422_exp.py install <mode> --dry-run
  python tools/mlmode_s9_422_exp.py install <mode> --port COM3 --force   # 默认 --no-lv
  python tools/mlmode_s9_422_exp.py restore <mode> --port COM3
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
import _422_tables as T422      # noqa: E402

P06_BASE = base.P06_BASE
P09_BASE = base.P09_BASE

# === H.264 10-bit 4:2:2 DESC 行 ===
# 与原厂 4:2:2 条目同址同构 0x60B：
#   +0x04 = width, +0x08 = height, +0x40 = slice0_mb_rows, +0x48 = s1, +0x4C = mbs
#   +0x44 = stride（H.264 硬件编码器读取；HEVC 路径不使用，故原 mlmode_s9.py 未写）
#
# 【U1 修复】锚点不再只改 1 条：一个菜单槽在 0x11D620000 的扁平记录数组里是一段
# 连续 run（步长 0x18 = DESC_ptr/subA_ptr/subB_ptr），run 内每条记录的 (w,h) 相同、
# 只有 f0C/f20/码率不同 —— 那就是同一槽的全部画质变体。只改 1 条时，机内菜单实际
# 选中的变体大概率不是被改的那条（命中率 16%）。_desc422_ops 默认按 run 全量展开。
UHD4K_25P_422_DESCS = [(0x11D55D620, 1)]   # 3840x2160 25p/29.97p 槽（run UHD25 n=8）
UHD4K_2997P_422_DESCS = [(0x11D55E2E0, 1)] # 同上槽的另一锚点（展开后同一 run）
UHD4K_50P_422_DESCS = [(0x11D55FB40, 1)]   # 3840x2160 50p/59.94p 槽（run UHD50 n=12）
UHD4K_5994P_422_DESCS = [(0x11D560680, 1)] # 同上槽的另一锚点
C4K_25P_422_DESCS   = [(0x11D5634A0, 1)]   # 4096x2160 25p 槽（run C4K25 n=3）
C4K_50P_422_DESCS   = [(0x11D564040, 1)]   # 4096x2160 50p 槽（run C4K50 n=12）
FHD_100P_422_DESCS  = [(0x11D550AE0, 1)]   # 1920x1080 100p/120p/96p/60p/48p 槽（run FHD100 n=12）
FHD_120P_422_DESCS  = [(0x11D5509C0, 2)]   # 1920x1080 120p 双切片槽（run FHD120 n=4，全 sl=2）

# 库存字段快照（fw 0210 P06 实测 dump）。_desc422_ops 用它做 stock 断言：
# 任何一条对不上 -> 说明地址表或固件版本变了，立刻失败而不是盲写。
# 结构（0x60B，H.264 分支）：+0x04=w, +0x08=h, +0x40=s0, +0x44=stride(库存恒 0),
#                             +0x48=s1, +0x4C=mbs, +0x3C=slice 数
STOCK_422_DESC = T422.STOCK_422_SIBLING

# 全局开关：True = 按 run 全量展开（U1 默认）；False = 只写锚点（旧行为，仅用于 A/B 对照）
EXPAND_SIBLINGS = True

# 真机实拍验证通过的 4:2:2 档位（证据 -> 实测 ffprobe 结果）。
# 只有列在这里的档位才允许被 mlmood.py 当作稳定档展示、被网页激活器标为「已验证」。
VERIFIED_422_MODES = {
    "x422_4k_5994p": {
        "evidence": "P1057925.MOV: H.264 High 4:2:2 3840x2160 yuv422p10le "
                    "59.940p (60000/1001) 190.5 Mbps 540帧/9.0s, OTHER 0",
        "fps": 59.94,
        "wh": (3840, 2160),
    },
}

# 每个档位目标码率（Mbps）——来自菜单条目。DESC 的 +0x2C(bps)/+0x30(kbps)
# 库存值属 1920x1080 兄弟记录(400M/600M)，对 4:2:2 的 200M/150M 档明显过高，
# 会导致编码器按 600M 灌流、超出 SD 写速 → 停录卡死 / 文件不落盘。
MODE_BPS = {
    "x422_cs4k_25p": 150, "x422_cs4k_240": 200, "x422_cs4k_83": 200,
    "x422_3kog_2880": 200, "x422_4k_og_50p": 200, "x422_3kog_2976": 200, "x422_2kog_60p": 200,
    "x422_2kog_120p": 150, "x422_3k_cs_120p": 150, "x422_24k_og_100p": 150,
    "x422_3kog_100p": 150,
    "x422_4k_25p": 200, "x422_4k_2997p": 200, "x422_4k_5994p": 200,
    "x422_c4k_25p": 150, "x422_c4k_50p": 200, "x422_fhd_100p": 150, "x422_fhd_120p": 150,
}
_FORCE_BPS = None

# 4:2:2 10-bit 每像素字节数（Y 10bit 4:2:2 = 2 sample/px * 10bit = 2.5 B/px）
BYTES_PER_PX_422_10B = 2.5


def _run_of(dva: int) -> str:
    """返回该 DESC 所属的 run 名；不在任何已知 run 内 -> KeyError。"""
    try:
        return T422.DESC_422_RUN[dva]
    except KeyError:
        raise KeyError("DESC 0x%09X 不属于任何已知兄弟 run —— 先跑 tools/_gen_422_tables.py 更新表" % dva)


def _expand_run(descs: List[Tuple[int, int]]) -> List[Tuple[int, int]]:
    """把锚点列表展开成整槽 run 的全量 DESC 列表（按 run 内库存顺序，去重保序）。

    切片数取库存值（SIBLING_422_RUN 里带），因此传入的切片数只在 run 未知时作为兜底。
    """
    if not EXPAND_SIBLINGS:
        return list(descs)
    seen = []
    out = []
    for dva, sl in descs:
        run = _run_of(dva)
        _w, _h, members = T422.SIBLING_422_RUN[run]
        for mdva, msl, _f0c, _f20, _br in members:
            if mdva in seen:
                continue
            seen.append(mdva)
            out.append((mdva, msl))
    return out


def _buf_capacity(dva: int) -> int:
    """该 DESC 所属缓冲子表的最大条目（字节）= 编码器缓冲池上界。"""
    suba = T422.DESC_422_SUBA[dva]
    return T422.STOCK_422_SUBTAB_MAX[suba]


def _check_buf_capacity(dva: int, w: int, h: int) -> float:
    """U2 门限：4:2:2 10-bit 单帧字节数必须 <= 该族缓冲池上界。返回占用比。"""
    need = w * h * BYTES_PER_PX_422_10B
    cap = _buf_capacity(dva)
    ratio = need / float(cap)
    if need > cap:
        raise ValueError(
            "422 缓冲溢出 @0x%09X: %dx%d 需 %.1f MB > subA 0x%09X 上限 %.1f MB"
            % (dva, w, h, need / 1048576.0, T422.DESC_422_SUBA[dva], cap / 1048576.0))
    return ratio


def _hlen(w: int, h: int) -> bool:
    """H.264 16x16 宏块对齐：w 必须是 16 的倍数。"""
    return w % 16 == 0


def _desc422_ops(descs: List[Tuple[int, int]], w: int, h: int,
                 stride: Optional[int] = None,
                 expand: Optional[bool] = None):
    """H.264 4:2:2 DESC 几何写入（U1：默认按整槽 run 全量展开）。

    - 单切片：s0 = ceil(h/16), s1 = 0, mbs = 0
    - 双切片：s0 = mb_h//2, s1 = mb_h-s0, mbs = mb_w*s0（FHD 120p 库存即 34+34）
    - +0x44 stride：库存 61 条 H.264 记录全部为 0（编码器自行推导），
      默认**不写**；只有显式传 stride 才写。
    - 每条字段都带 stock 断言（STOCK_422_DESC / STOCK_422_SIBLING），地址表或固件一变立刻失败。
    - U2 门限：每个 DESC 目标几何的 4:2:2 10-bit 单帧字节必须 <= 其 subA 缓冲池上界。
    """
    if not _hlen(w, h):
        raise ValueError("H.264 422: width %d is not 16-aligned" % w)
    use_expand = EXPAND_SIBLINGS if expand is None else expand
    targets = _expand_run(descs) if use_expand else list(descs)
    mb_w = w >> 4
    mb_h = (h + 15) >> 4
    out = []
    for dva, sl in targets:
        if dva not in STOCK_422_DESC:
            raise KeyError("无库存快照的 422 DESC 0x%09X —— 先 dump 校验再加入地址表" % dva)
        sw, sh, ss0, ss1, smbs = STOCK_422_DESC[dva]
        _check_buf_capacity(dva, w, h)          # U2：缓冲池上界硬门限
        if sl == 2:
            s0 = mb_h // 2
            s1 = mb_h - s0
            mbs = mb_w * s0
        else:
            s0, s1, mbs = mb_h, 0, 0
        out.extend([
            ("u32", dva + 0x04, w,  sw),
            ("u32", dva + 0x08, h,  sh),
            ("u32", dva + 0x40, s0, ss0),
            ("u32", dva + 0x48, s1, ss1),
            ("u32", dva + 0x4C, mbs, smbs),
        ])
        if stride is not None:
            out.append(("u32", dva + 0x44, stride, 0))
        if _FORCE_BPS:
            out.append(("u32", dva + 0x2C, int(_FORCE_BPS) * 1000000, None))
            out.append(("u32", dva + 0x30, int(_FORCE_BPS) * 1000, None))
    return out


def desc_coverage(descs: List[Tuple[int, int]]) -> Tuple[int, int]:
    """返回 (展开后覆盖的 DESC 条数, 涉及 run 数) —— 用于 list/审计展示覆盖率。"""
    exp = _expand_run(descs)
    runs = sorted({_run_of(d) for d, _sl in descs})
    return len(exp), len(runs)


# HEVC 专属结构区（P06）：4:2:2 试验一律不写，保证"只换编码路径"单变量成立。
#   0x11D550000-0x11D570000 : HEVC DESC 行（UHD4K/C4K/6K OG 全族）
#   0x11D627000-0x11D634000 : HEVC TILE 入口表 + RECTS 数组 + WH 数组
# 注意：422 自己的 DESC（0x11D55D620 等）也落在第一个区内，所以 strip 必须
# 在 append 422 DESC 之前执行（_build_shared_layer 即此顺序）。
HEVC_ONLY_REGIONS = ((0x11D550000, 0x11D570000, "HEVC-DESC"),
                     (0x11D627000, 0x11D634000, "HEVC-TILE"))


def _strip_hevc_tiles(ops):
    """丢弃 HEVC DESC + TILE 全族 qword（422 试验只验证 H.264 编码路径）。"""
    keep = []
    for op in ops:
        va = op[1]
        if isinstance(va, int) and any(lo <= va < hi for lo, hi, _n in HEVC_ONLY_REGIONS):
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
    """4K/C4K CinemaScope 4:2:2。

    两条出口几何不同：UHD 分支 = 3840×h_uhd，C4K 分支 = 4096×h_c4k。
    旧版把两条都写成 3840×h_uhd（C4K DESC 被污染成 3840 宽），这里分开写。
    """
    ops = base._build_cs4k(crop_uhd, crop_c4k, h_uhd, h_c4k, lv_h,
                           asp_uhd, asp_c4k, high_fps, lv)
    out = _strip_hevc_tiles(ops)
    if high_fps:
        out.extend(_desc422_ops(UHD4K_50P_422_DESCS, 3840, h_uhd))
        out.extend(_desc422_ops(C4K_50P_422_DESCS, 4096, h_c4k))
    else:
        out.extend(_desc422_ops(UHD4K_25P_422_DESCS, 3840, h_uhd))
        out.extend(_desc422_ops(C4K_25P_422_DESCS, 4096, h_c4k))
    return out


def _u_build_fhd_hfr422(w, h, lv, crop_wh, lv_asp, route_xpan, is_pal100,
                        drv=None, timing=None):
    """FHD HFR 4:2:2 档。drv / timing 必须与几何匹配。

    * 3:2 Open Gate (2K / 2.4K / 3K) 需要全高读出：
        - 2K OG 1920x1280 -> drv=0x06 (act 2020x1352) + 原厂 3x3 100p 时序块
        - 2.4K/3K OG     -> drv=0x09 (act 3032x2012) + 合成 100p 时序块 (hmax=464/vmax=2069)
    * 全宽宽银幕 3K CS 2880x1152 才用 drv=0x17 (act 3032x1176, 原生 100p 时序, 半高)。

    旧版无条件用 0x17：3:2 几何 (h=1280/1600/1920) 全部垂直越界 3032x1176，
    必被传感器裁掉下半幅 -> 拉扁 / 冻结。此处按 drv 有效窗硬校验，错配直接抛错。
    """
    if drv is None:
        drv = base.DRV_FHD_HFR_22
    row_va, blk_va, synth = timing if timing is not None else (None, None, None)
    aw, ah = _DRV_ACTIVE.get(drv, (0, 0))
    if ah and h > ah:
        raise AssertionError(
            "%dx%d 无法用 drv=0x%02X（有效窗 %dx%d，垂直越界 %d 行）"
            % (w, h, drv, aw, ah, h - ah))
    ops = base._build_fhd_hfr_og(drv, w, h, row_va, blk_va, synth, lv,
                                 crop_wh=crop_wh, lv_asp=lv_asp,
                                 route_xpan=route_xpan)
    descs = FHD_100P_422_DESCS if is_pal100 else FHD_120P_422_DESCS
    return _build_shared_layer(ops, descs, w, h)


# 各 drv 的传感器有效读出窗（宽, 高）。数值取自 tools/mlmode_s9.py 的驱动注释，
# 用于把"输出几何 vs 驱动窗"的错配在离线阶段就拦下来。
_DRV_ACTIVE = {
    0x06: (2020, 1352),   # 11-bit 3x3 FF 2K OG
    0x08: (3032, 2012),   # 12-bit 2x2 FF 3K OG
    0x09: (3032, 2012),   # 11-bit 2x2 FF 3K OG
    0x0C: (6064, 2360),   # 11-bit 1x1 6K 宽银幕
    0x17: (3032, 1176),   # 11-bit 2x2 全宽半高（3K CS 专用）
}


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
    # ===== Batch A: 标准几何 4:2:2（编码器尺寸全部落在原生 {3840x2160,4096x2160,1920x1080}）=====
    "x422_4k_25p": {
        "src": "S6_3kog_2880 (encoder dims stock 3840x2160, UHD25 family)",
        "title": "[EXP] 4K Open Gate 3840x2160 25p (from 3:2 crop, anamorphic) -> H.264 10-bit 4:2:2 200M",
        "menu":  "MOV / 4K (3840x2160) 25p 10-bit H.264 4:2:2 200M",
        "build": lambda lv: _u_build_3kog422(3840, 2160, 1920, 1920, lv, descs=UHD4K_25P_422_DESCS),
    },
    "x422_4k_2997p": {
        "src": "S6_3kog_2880 (NTSC 29.97p, UHD25 family)",
        "title": "[EXP] 4K Open Gate 3840x2160 29.97p (NTSC, 3:2 crop anamorphic) -> H.264 10-bit 4:2:2 200M",
        "menu":  "MOV / 4K (3840x2160) 29.97p 10-bit H.264 4:2:2 200M [NTSC]",
        "build": lambda lv: _u_build_3kog422(3840, 2160, 1920, 1920, lv, descs=UHD4K_2997P_422_DESCS),
    },
    "x422_4k_5994p": {
        "src": "S6_3kog_2880 (NTSC 59.94p, UHD50 family)",
        "title": "[EXP] 4K Open Gate 3840x2160 59.94p (NTSC, 3:2 crop anamorphic) -> H.264 10-bit 4:2:2 200M",
        "menu":  "MOV / 4K (3840x2160) 59.94p 10-bit H.264 4:2:2 200M [NTSC]",
        "build": lambda lv: _u_build_3kog422(3840, 2160, 1920, 1920, lv, descs=UHD4K_5994P_422_DESCS),
    },
    "x422_c4k_25p": {
        "src": "S3_cs4k_25p (DCI 4K native 4096x2160)",
        "title": "[EXP] C4K 4096x2160 25p -> H.264 10-bit 4:2:2 150M",
        "menu":  "MOV / C4K (4096x2160) 25p 10-bit H.264 4:2:2 150M",
        "build": lambda lv: _u_build_cs4k422((5952,3348),(5952,3136),2160,2160,1080,(16,9),(256,135),False,lv),
    },
    "x422_c4k_50p": {
        "src": "S4_cs4k_240 (DCI 4K native 4096x2160)",
        "title": "[EXP] C4K 4096x2160 50p -> H.264 10-bit 4:2:2 200M",
        "menu":  "MOV / C4K (4096x2160) 50p 10-bit H.264 4:2:2 200M",
        "build": lambda lv: _u_build_cs4k422((5952,3348),(5952,3136),2160,2160,1080,(16,9),(256,135),True,lv),
    },
    "x422_fhd_100p": {
        "src": "S9_3k_cs_120p (FHD native 1920x1080)",
        "title": "[EXP] FHD 1920x1080 100p -> H.264 10-bit 4:2:2 150M",
        "menu":  "MOV / FHD 100.00p 10-bit H.264 4:2:2 150M",
        "build": lambda lv: _u_build_fhd_hfr422(
            1920, 1080, lv, (3840,2160), (16,9), False, True,
            drv=base.DRV_FHD_HFR_22, timing=None),
    },
    "x422_fhd_120p": {
        "src": "S8_2kog_120p (FHD native 1920x1080)",
        "title": "[EXP] FHD 1920x1080 119.88p -> H.264 10-bit 4:2:2 150M",
        "menu":  "MOV / FHD 119.88p 10-bit H.264 4:2:2 150M [NTSC]",
        "build": lambda lv: _u_build_fhd_hfr422(
            1920, 1080, lv, (3840,2160), (16,9), False, False,
            drv=base.DRV_FHD_HFR_22, timing=None),
    },
    "x422_3kog_2880": {
        "src": "S6_3kog_2880",
        "title": "[EXP] 3K Open Gate 2880x1920 50p -> H.264 10-bit 4:2:2 200M",
        "menu":  "MOV / 4K (3840x2160) 50p 10-bit H.264 4:2:2 200M (探索版，未实测)",
        "build": lambda lv: _u_build_3kog422(2880, 1920, 1440, 1440, lv),
    },
    "x422_4k_og_50p": {
        "src": "S6_3kog_2880 (encoder dims kept stock 3840x2160)",
        "title": "[EXP] 4K Open Gate 3840x2160 (from 3:2 crop 5952x3968, anamorphic) 50p -> H.264 10-bit 4:2:2 200M",
        "menu":  "MOV / 4K (3840x2160) 50p 10-bit H.264 4:2:2 200M (探索版，未实测)",
        "build": lambda lv: _u_build_3kog422(3840, 2160, 1920, 1920, lv),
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
        "build": lambda lv: _u_build_fhd_hfr422(
            1920, 1280, lv, (5952, 3968), (3, 2), False, True,
            drv=base.DRV_2K_OG_11B,
            timing=(base.TIMING_ROW_2K100_VA, base.TIMING_100P_3X3_VA, None)),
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
        "build": lambda lv: _u_build_fhd_hfr422(
            2400, 1600, lv, (5952, 3968), (3, 2), False, True,
            drv=base.DRV_3K_OG_11B,
            timing=(base.TIMING_ROW_3K100_VA, base.SCR_TIM_3K100_VA,
                    base.TIMING_3K100_SYNTH_U32)),
    },
    "x422_3kog_100p": {
        "src": "S12_3kog_100p",
        "title": "[EXP][HIGH-RISK] 3K Open Gate 2880x1920 100p -> H.264 4:2:2 (553 MP/s)",
        "menu":  "MOV / FHD 100.00p 10-bit H.264 4:2:2 150M (探索版，未实测)",
        "build": lambda lv: _u_build_fhd_hfr422(
            2880, 1920, lv, (5952, 3968), (3, 2), False, True,
            drv=base.DRV_3K_OG_11B,
            timing=(base.TIMING_ROW_3K100_VA, base.SCR_TIM_3K100_VA,
                    base.TIMING_3K100_SYNTH_U32)),
    },
}


def cmd_list(args):
    print("=== [探索版 未实测] 4:2:2 试验档位清单 (%d 个) ===" % len(EXPERIMENTAL_MODES))
    print("    [!] 以下全部未在任何真机拍过片，禁止当作已验证档位使用。")
    print("    U1: 每个档位按整槽 run 全量改 DESC（命中率 100%，旧版只改锚点 = 16%）。")
    print("    U2: 每档先过缓冲门限：帧字节 w*h*%.1f 必须 <= 该 DESC 的 subA 缓冲池上界。"
          % BYTES_PER_PX_422_10B)
    tot_desc, tot_run = 0, 0
    for mid, info in EXPERIMENTAL_MODES.items():
        print("")
        print("  [%s] (来源 %s)" % (mid, info["src"]))
        print("      说明: %s" % info["title"])
        print("      菜单: %s" % info["menu"])
        try:
            ops = info["build"](False)
            dw = [va for kd, va, _v, _e in ops if isinstance(va, int) and kd == "u32"]
            addrs = sorted({dva for va in dw for dva in STOCK_422_DESC
                            if dva + 0x04 <= va < dva + 0x60})
            runs = sorted({_run_of(d) for d in addrs})
            cov = ["%s %d/%d" % (r, sum(1 for d in addrs if _run_of(d) == r),
                                 len(T422.SIBLING_422_RUN[r][2])) for r in runs]
            cap_min = min(_buf_capacity(d) for d in addrs) if addrs else 0
            frame = 0
            for d in addrs:
                wv = next((op[2] for op in ops if isinstance(op[1], int) and op[1] == d + 0x04), 0)
                hv = next((op[2] for op in ops if isinstance(op[1], int) and op[1] == d + 0x08), 0)
                frame = max(frame, int(wv * hv * BYTES_PER_PX_422_10B))
            tot_desc += len(addrs)
            tot_run += len(runs)
            print("      DESC: %d 条 / %d 槽 (%s)" % (len(addrs), len(runs), " ".join(cov)))
            print("      缓冲: 帧 %d B / 池 >=%d B = %.1fx 余量"
                  % (frame, cap_min, (float(cap_min) / frame) if frame else 0.0))
        except Exception as e:
            print("      [!] build 失败: %s" % e)
    print("")
    print("  合计：%d 个档位、累计 %d 条 DESC 写入（旧版锚点方案每档 1 条 = 16%% 命中）。"
          % (len(EXPERIMENTAL_MODES), tot_desc))
    return 0


def _set_bps(mode: str):
    """按档位设置目标码率覆盖（写入 DESC +0x2C/+0x30）。"""
    global _FORCE_BPS
    _FORCE_BPS = MODE_BPS.get(mode)


def cmd_install(args):
    _, p06, _, p09 = base._load_bins()
    info = EXPERIMENTAL_MODES[args.mode]
    _set_bps(args.mode)
    ops = info["build"](args.with_lv)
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
        # 读回抽检：FW 每 16 条抽 1 条 + 全部 scratch。
        # 热写途中 USB-CDC 掉线时写命令会被静默丢弃，没有回读就只能靠"取景冻死"才发现。
        fw_items = [q for q in qwords if not q[3]]
        probe = fw_items[::16] + [q for q in qwords if q[3]]
        bad = []
        for qva, _stk, pat, _scr in probe:
            rb = struct.unpack("<Q", mp._dq_bytes(c, qva, 8))[0]
            if rb != pat:
                bad.append((qva, rb, pat))
        if bad:
            raise RuntimeError(
                "Readback mismatch %d/%d @0x%x live=0x%016x expect=0x%016x "
                "—— USB 疑似掉线/失步，立即 restore 或扣电池 5 秒后重来"
                % (len(bad), len(probe), bad[0][0], bad[0][1], bad[0][2]))
        print("[%s] EXP install done: %d/%d qwords written, readback %d/%d OK (Live View %s)."
              % (port, written, len(qwords), len(probe), len(probe),
                 "ON(--with-lv)" if args.with_lv else "OFF(默认)"))
        print("!!! 现在切机内菜单到 H.264 4:2:2 150M/200M 条目并切回来一次，观察取景是否冻结。")
        return 0
    finally:
        try:
            c.close()
        except Exception:
            pass


def cmd_status(args):
    """对比真机与某 422 档的期望写入：PATCHED / STOCK / OTHER 计数。"""
    _, p06, _, p09 = base._load_bins()
    info = EXPERIMENTAL_MODES[args.mode]
    _set_bps(args.mode)
    ops = info["build"](False)
    qwords = base._compile_qwords(ops, p06, p09)
    c, port = mp._open_console(args.port)
    try:
        base._check_camera(c, port)
        pat = stk = oth = 0
        mism = []
        for qva, stock, patch_v, is_scr in qwords:
            cur = struct.unpack("<Q", mp._dq_bytes(c, qva, 8))[0]
            if patch_v == stock:
                if cur == stock:
                    stk += 1
                else:
                    oth += 1
            elif cur == patch_v:
                pat += 1
            elif is_scr and stock == 0 and cur == 0xFFFFFFFFFFFFFFFF:
                stk += 1
            elif cur == stock:
                stk += 1
            else:
                oth += 1
                if len(mism) < 8:
                    mism.append((qva, cur, patch_v, stock))
        print("[%s] EXP422 '%s' status: PATCHED %d / STOCK %d / OTHER %d (of %d)"
              % (port, args.mode, pat, stk, oth, len(qwords)))
        for qva, cur, pv, sv in mism:
            print("  OTHER 0x%x live=0x%016x expect_patch=0x%016x stock=0x%016x" % (qva, cur, pv, sv))
        return 0 if oth == 0 else 1
    finally:
        try:
            c.close()
        except Exception:
            pass


def cmd_restore(args):
    """把该 422 档位写过的 qword 全部还原为库存值，并清空其 scratch 区。

    与基座一致：先逆序还原 FW 指针/几何，再把 scratch（合成时序块、追加 DESC 区）归零。
    每档切档前跑一次，避免 4:2:2 各档共用 DESC 地址时互相叠写。
    """
    _, p06, _, p09 = base._load_bins()
    info = EXPERIMENTAL_MODES[args.mode]
    _set_bps(args.mode)
    ops = info["build"](args.with_lv)
    qwords = base._compile_qwords(ops, p06, p09)
    c, port = mp._open_console(args.port)
    try:
        base._check_camera(c, port)
        restored = 0
        for qva, stk, pat, is_scr in reversed(qwords):
            if is_scr:
                continue
            cur = struct.unpack("<Q", mp._dq_bytes(c, qva, 8))[0]
            if cur != stk:
                mp._eq_bytes(c, qva, struct.pack("<Q", stk))
                rb = struct.unpack("<Q", mp._dq_bytes(c, qva, 8))[0]
                if rb != stk:
                    raise RuntimeError("Restore mismatch @0x%x" % qva)
                restored += 1
        scr_cleared = 0
        for qva, stk, pat, is_scr in reversed(qwords):
            if is_scr and pat != 0:
                mp._eq_bytes(c, qva, struct.pack("<Q", 0))
                scr_cleared += 1
        print("[%s] EXP422 '%s' RESTORED TO STOCK (%d qwords, %d scratch zeroed)."
              % (port, args.mode, restored, scr_cleared))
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
    p.add_argument("--with-lv", action="store_true",
                   help="opt-in True Live View 热写（默认关闭；热写 0x11CC5FA74.. 会致 USB-CDC 掉线）")
    p.add_argument("--no-lv", action="store_true", help=argparse.SUPPRESS)  # 旧命令兼容，等价于默认
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_install)
    p = sub.add_parser("status")
    p.add_argument("mode")
    p.add_argument("--port", default=None)
    p.add_argument("--with-lv", action="store_true")
    p.set_defaults(fn=cmd_status)
    p = sub.add_parser("restore")
    p.add_argument("mode")
    p.add_argument("--port", default=None)
    p.add_argument("--with-lv", action="store_true",
                   help="与安装时一致才还原得干净（install 用过 --with-lv 时这里也要带）")
    p.add_argument("--no-lv", action="store_true", help=argparse.SUPPRESS)
    p.set_defaults(fn=cmd_restore)
    args = ap.parse_args()
    if not getattr(args, "fn", None):
        ap.print_help()
        return 1
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())

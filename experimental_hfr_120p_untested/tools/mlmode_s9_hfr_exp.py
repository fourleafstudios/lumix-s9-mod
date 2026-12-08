#!/usr/bin/env python3
# ============================================================================
# 【探索版 · 未实测】HFR 100/120p 传感器时序探针（10 档）
# 本文件是从 tools/mlmode_s9.py 的 2026-12-08 工作区 WIP 中抽取的 10 个
# [EXP-E1..E10] 探针档，单独隔离在这里。它们【没有一档在 DC-S9 真机拍过片】，
# 不属 data/verified_modes_manifest.json 的 PASS 清单，禁止当作已验证档位。
# 复原：扣电池 5 秒（100% RAM-only，不断电即消失，不会变砖）。
# 验收：ffprobe 确认 pix_fmt + hfr_verify.py 几何/无复制帧，通过后升正式档。
# ============================================================================
# -*- coding: utf-8 -*-
"""mlmode_s9.py — DC-S9 (MC8259 FW 0210) 全画幅自定义录制模式统一引擎（Lightbulb v9/B25 完整移植版，100% RAM-only）

完整解决此前 S9 上 4K CinemaScope 与 3K Open Gate 48/50/60p 失败的全部 6 层同步问题：
  Layer 1: 主传感器模式 LUT (`0x11E3CD960`) 切至原生全幅读出档：
           - `0x08` = 3052x2034 (act 3032x2012) 12-bit 2x2 binning（原生自带 23.98..59.94p 全部 8 档时序！）
           - `0x0C` = 6104x2402 (act 6064x2360) 11-bit 1x1 全宽宽银幕（原生自带 47.95/48/50/59.94p 时序！）
  Layer 2: ISP 裁切矩阵 (`0x11E3D78E0`) + **Lightbulb B25 核心突破：APS-C C4K 硬编码裁切绕过 (`0x11CBE9EFC/904`)**
           （此前 C4K 50p 改表无效正是因为 `0x11CBE9EFC` 硬编码了 `mov w0,#4128 / #2176`！）
  Layer 3: 全部 6 处 P06 几何/ISP 缩放器 `MOVZ` 指令 + **P09 Venus VCL 尺寸分派开关 (`0x11EE172D4..42C`)**
           （此前 S9 只改了 2 处且漏了 P09 VCL，导致 ISP 与编码器行数失配、停录卡死！）
  Layer 4: 10-bit HEVC 4:2:0 LongGOP `DESC` (`0x60`B) + 全套 2-col / 1-col 多切片 `TILE` (`RECTS` + `WH` + 平衡 CTU 行列数组)
           （绝不破坏 2-col 分列结构；自定义 CTU 数组存于干净的 `0x11E5B6000` 暂存区，零冲突、一键复原！）
  Layer 5: **True Live View 真实比例取景**（Lightbulb B25 2.4.1 已实机验证：`aspect_enum_to_wh` `0x11CC85D6C` +
           `disp_letterbox_wrapper` `0x11CC5FA74..AA4` 原地 13 指令重映射 + `LV_MATCH`/`LV_POOL`，可选 `--no-lv` 关闭）

内置 6 个模式（全部走 10-bit HEVC 4:2:0，规避 H.264 4:2:2 停录卡死）：
  - `3kog_2976` : 3K Open Gate **2976×1984** @ 48/50/60p (2x2 binning, 精确 5952×3968÷2, 平衡 CTU 16+16+15+15, 挂 MOV 4K 50/60/48p)
  - `3kog_2880` : 3K Open Gate **2880×1920** @ 48/50/60p (2x2 binning, S5 II 实机零报错黄金尺寸, 挂 MOV 4K 50/60/48p)
  - `cs4k_240`  : 4K CinemaScope **2.40:1 / 2.37:1** @ 48/50/60p (`3840×1600` UHD + `4096×1728` C4K, 全宽 11-bit `0x0C`, 真实比例)
  - `cs4k_83`   : 4K XPan 全宽 **8:3** @ 48/50/60p (`3840×1440` UHD + `4096×1536` C4K, 100% 满宽 5952, 真实比例)
  - `cs4k_25p`  : 4K CinemaScope **2.40:1 / 2.37:1** @ 24/25/30p (`3840×1600` UHD + `4096×1728` C4K, 解决此前 25p 卡死)
  - `cs6k_25p`  : 6K CinemaScope **5952×2512** @ 24/25/30p (升级已成片 6K CS 25p，支持全 24/25/30p + True 2.37:1 Live View)

用法：
  python 10_工具_CODE/mlmode_s9.py selftest
  python 10_工具_CODE/mlmode_s9.py list
  python 10_工具_CODE/mlmode_s9.py install <mode> [--port COM3] [--no-lv] [--dry-run]
  python 10_工具_CODE/mlmode_s9.py status  <mode> [--port COM3]
  python 10_工具_CODE/mlmode_s9.py restore <mode> [--port COM3]
"""
import argparse
import os
import struct
import sys
import time
from typing import Dict, List, Optional, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
# 复用仓库正式 tools/ 下的共享库（mlprores 等）；本目录只放引擎，不改动它们。
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "..", "tools")))
import mlprores as mp  # noqa: E402

P06_BASE = 0x11C336000
P09_BASE = 0x11ECF6000

# Dedicated 4 KiB scratch RAM for custom CTU col/row arrays (disjoint from mlcsvcl 0x11E5AD000..B4FFF & ml3kog 0x11E5B5000..B5FFF)
SCR_CTU_BASE       = 0x11E5B6000
SCR_4K_COLS_VA     = SCR_CTU_BASE + 0x000
SCR_4K_ROWS4_VA    = SCR_CTU_BASE + 0x040
SCR_4K_ROWS8_VA    = SCR_CTU_BASE + 0x080
SCR_4K_ROWS6_VA    = SCR_CTU_BASE + 0x0C0
SCR_C4K_COLS_VA    = SCR_CTU_BASE + 0x100
SCR_C4K_ROWS4_VA   = SCR_CTU_BASE + 0x140
SCR_C4K_ROWS8_VA   = SCR_CTU_BASE + 0x180
SCR_C4K_ROWS6_VA   = SCR_CTU_BASE + 0x1C0
SCR_6K_ROWS4_VA    = SCR_CTU_BASE + 0x200
SCR_FHD_ROWS4_VA   = SCR_CTU_BASE + 0x240
SCR_FHD_COLS2_VA   = SCR_CTU_BASE + 0x280  # 2-col CTU col array [2, w0//32, 0] for FHD HFR 2-core upgrade
SCR_TIM_3K100_VA   = SCR_CTU_BASE + 0x300  # 40B synthesized drv=0x09 100.04p timing (hmax=448, vmax=2142, ws5=60)
SCR_TIM_2K100_VA   = SCR_CTU_BASE + 0x340  # 40B synthesized drv=0x09 1352-line timing
SCR_TIM_HFR120_VA  = SCR_CTU_BASE + 0x380  # 40B synthesized HFR 120p/100p timing (3K OG 120 / 6K CS 120 / 6K 1x1 100)
SCR_FHD_2T_RECTS_VA = SCR_CTU_BASE + 0x400  # 80B 2-col TILE RECTS struct (matches TILE_4K_2T_4R / TILE_6KOG_2T_4R)
SCR_FHD_2T_WH_VA    = SCR_CTU_BASE + 0x480  # 32B 2-col TILE WH array [(w0, h), (w1, h), (0, 0), (0, 0)]

# Layer 1: Master Sensor-Mode LUT @ 0x11E3CD960
LUT_DRV_BASE        = 0x11E3CD960
LUT_SLOTS_APSC_4K60 = [33, 34, 35, 36, 85, 86, 87, 88]  # stock 0x0E (APS-C 4184x2362)
LUT_SLOTS_FF_6K     = [37, 38, 39, 40]                  # stock 0x01 (FF 6104x4082)
LUT_SLOTS_FHD_HFR   = [49, 50, 52, 53, 54]              # stock 49/52=0x11, 50=0x18 (PAL FF 100p!), 53/54=0x17
DRV_6K_12B          = 0x01
DRV_6K_1X3_11B      = 0x04  # 6104x1358 (act 6064x1342) 11-bit 1x3 full-width (min_hmax=350; 6K Wide 119.88p!)
DRV_2K_OG_11B       = 0x06  # 2028x1352 (act 2020x1352) 11-bit 3x3 (FF 2K OG 120p/100p!)
DRV_3K_OG_12B       = 0x08  # 3052x2034 (act 3032x2012) 12-bit 2x2 (native 23.98..59.94p!)
DRV_3K_OG_11B       = 0x09  # 3042x2026 (act 3032x2012) 11-bit 2x2 (min_hmax=350; FF 3K OG 100p PASS / 120p exp!)
DRV_6K_SCOPE_11B    = 0x0C  # 6104x2402 (act 6064x2360) 11-bit 1x1 (min_hmax=350; native 48..60p / 100p exp!)
DRV_APSC_4K60       = 0x0E
DRV_FHD_HFR_22      = 0x17  # 3052x1198 (act 3032x1176) 11-bit 2x2 Full-Width (native 100p & 119.88p!)
DRV_6K_1X3_12B      = 0x18  # 6104x1370 (act 6064x1136) 12-bit 1x3 Full-Width (stock PAL 100p 600x1600, min_hmax=519)

# Sensor Timing Table (0x11E3F58C0, 16B rows {u32 drv, u16 fps*100, u16 0, u64 timing_ptr})
# Unused drv=0x02 slots 0x11E3F5900..930 repurposed for missing HFR pairs
TIMING_ROW_2K100_VA  = 0x11E3F5900  # stock: drv=0x02, 5994, ptr=0x11E3EB918
TIMING_ROW_3K100_VA  = 0x11E3F5910  # stock: drv=0x02, 5000, ptr=0x11E3EB8F0
TIMING_ROW_EXP1_VA   = 0x11E3F5920  # stock: drv=0x02, 4795, ptr=0x11E3EB8A0 (repurposed for drv=0x04 119.88p / drv=0x0C 100p)
TIMING_ROW_3K120_VA  = 0x11E3F5B70  # stock: drv=0x09, 11988, ptr=0x11E3EC1D8 (hmax=455, vmax=1760, ws5=62)
TIMING_100P_3X3_VA   = 0x11E3EBBC0  # stock drv=0x11 100.00p (hmax=480, vmax=2000, +0x04=0xFFFE0000)
# drv=0x09 (3032x2012 11b 2x2, min_hmax=350, min_vmax=2068): hmax=448 (0x1C0, stock drv=0x15), vmax=2142 (0x85E, diff=+74), ws5=60 (0x3C) -> 100.04p (HW-VERIFIED PASS!)
TIMING_3K100_SYNTH_U32 = [0x00017700, 0x00000000, 0x01C001C0, 0x0000085E, 0x00000000, 0x0000003C, 0, 0, 0, 0]

# 2K OG @100p: force 1352-line readout (3:2) instead of 16:9 window.
# fps = 96e6/(hmax*vmax); hmax=710 vmax=1352 -> 100.008 fps
TIMING_2K100_SYNTH_U32 = [0x00017700, 0x00000000, 0x02C602C6, 0x00000548, 0x00000000, 0x000000E6, 0, 0, 0, 0]

# Experimental HFR 120p / 100p synthesized timing blocks (96 MHz pxclk = 0x00017700):
# NOTE (Audit #1): 96/96 stock FW 0210 timing blocks enforce EVEN vmax and EVEN ws5 (Bayer RGGB parity!).
# 1) drv=0x09 119.834p (V-blank preserved: vmax=2142 [EVEN, exact S12 +74 vs 2068], hmax=374 [+24 vs 350], ws5=60 [EVEN])
TIMING_3K120_H374_U32  = [0x00017700, 0x00000000, 0x01760176, 0x0000085E, 0x00000000, 0x0000003C, 0, 0, 0, 0]
# E15: 保住水平消隐、只压垂直总行数。440x1820 = 800800 -> 96e6/800800 = 119.8801 fps
#   hblank = 440*16-5952 = 1088 px (已验证100p是1216) | vblank = 1820*2-3306 = 334 行 (已验证100p是316)
#   对照 E6 的 374x2142: hblank 只剩 32 px -> 冻机
TIMING_3K120_H440_U32  = [0x00017700, 0x00000000, 0x01B801B8, 0x0000071C, 0x00000000, 0x0000003E, 0, 0, 0, 0]# 2) drv=0x09 119.847p (H-blank relaxed: hmax=384 [3x128, +34 vs 350], vmax=2086 [EVEN, +18 vs 2068], ws5=58 [EVEN])
TIMING_3K120_H384_U32  = [0x00017700, 0x00000000, 0x01800180, 0x00000826, 0x00000000, 0x0000003A, 0, 0, 0, 0]
TIMING_3K120_CLK96B_U32 = [0x00017700, 0x00000000, 0x01810181, 0x00000820, 0x00000000, 0x0000003E, 0, 0, 0, 0]
TIMING_3K120_CLK96_U32 = [0x00017700, 0x00000000, 0x01900190, 0x000007D2, 0x00000000, 0x0000003E, 0, 0, 0, 0]
# E18: 3K OG 120p @ 现有时钟 96.0MHz (0x17700)，hmax=400 / vmax=2002。
#   400*2002 = 800800 -> 96e6/800800 = 119.8801 fps。
#   水平消隐 400*16-5952 = 448 px（E6 的 374 只有 32 px 才冻机，这里留 14 倍）
#   垂直消隐 2002*2-3968 = 36 行 —— CMOS 卷帘的 vblank 可以很小，这是本档唯一赌注。
#   同频另一组平衡解 385x2080（hblank 208 / vblank 192）作为后备。
TIMING_3K120_CLK115_U32 = [0x0001C200, 0x00000000, 0x01C001C0, 0x00000861, 0x00000000, 0x0000003E, 0, 0, 0, 0]
# E17: 3K OG 120p。时钟 96.0MHz -> 115.2MHz (0x17700 -> 0x1C200)，hmax 保持已验证的 448，
#   vmax 2142 -> 2145。448*2145=960960，115200000/960960 = 119.8801 fps。
#   水平消隐 448*16-5952 = 1216 px、垂直消隐 2145*2-3968 = 322 行 —— 与已验证 100p (1216/316) 同级。
#   对照：96MHz 下 119.88p 的唯一整数解是 400x2002，垂直消隐只剩 36 行 -> 不可用。
# 3) drv=0x04 (1x3 6064x1342, min_hmax=350) 119.880p EXACT: hmax=520 (0x208), vmax=1540 (0x604, +182 vs raw_h=1358), ws5=200 (0xC8); preserves stock b1=0xFFFE0000 & w8=0xFFFC0000!
TIMING_6K120_DRV04_U32 = [0x00017700, 0xFFFE0000, 0x02080208, 0x00000604, 0x00000000, 0x000000C8, 0, 0, 0xFFFC0000, 0]
# 4) drv=0x0C (1x1 6064x2360, min_hmax=350) 100.000p EXACT: hmax=384 (0x180, +34 vs 350), vmax=2500 (0x9C4, +98 vs raw_h=2402), ws5=160 (0xA0)
TIMING_6K100_DRV0C_U32 = [0x00017700, 0x00000000, 0x01800180, 0x000009C4, 0x00000000, 0x000000A0, 0, 0, 0, 0]

# Layer 2: ISP Crop Table @ 0x11E3D78E0 (8 blocks x 7 cols x 8B)
# col0=4:3, col1=3:2, col2=16:9, col3=1:1, col4=17:9, col5=XPan(65:24), col6=2:1
ISP_CROP_GRP1_VAS       = [0x11E3D7918 + i * 8 for i in range(7)]               # blk1 ALL 7 cols (stock 3984x2240; USED BY FHD 100/120p!)
ISP_CROP_FF_16_9_VAS    = [0x11E3D78F0, 0x11E3D7998, 0x11E3D79D0, 0x11E3D7A78]  # blk0/3/4/7 col2
ISP_CROP_3KOG_APSC_VAS  = [0x11E3D7958, 0x11E3D7960, 0x11E3D7A00, 0x11E3D7A08]  # blk2/5 col1+col2
ISP_CROP_XPAN_16_9_VAS  = [0x11E3D7960, 0x11E3D7978, 0x11E3D7A08, 0x11E3D7A20]  # blk2/5 col2+col5
ISP_CROP_XPAN_C4K_VAS   = [0x11E3D7970, 0x11E3D7A18]                            # blk2/5 col4
ISP_CROP_FF_17_9_VAS    = [0x11E3D7900, 0x11E3D7A50, 0x11E3D7A88]               # blk0/6/7 col4
ISP_CROP_BLK6_3_2_VA    = 0x11E3D7A38                                           # blk6 col1 (6K OG/CS)
# B25 Hardcoded APS-C C4K crop bypass!
CROP_C4K_W_VA = 0x11CBE9EFC  # mov w0, #4128 (0x52820400)
CROP_C4K_H_VA = 0x11CBE9F04  # mov w0, #2176 (0x52811000)

# Layer 3: P09 Venus VCL Sizing Switch
VCL_3840_A_VA = 0x11EE172AC  # mov w6, #3840 (0x5281E006) — main UHD branch width!
VCL_2160_A_VA = 0x11EE172D4  # mov w5, #2160 (0x52810E05)
VCL_3840_B_VA = 0x11EE17410  # mov w6, #3840 (0x5281E006)
VCL_2160_B_VA = 0x11EE1741C  # mov w5, #2160 (0x52810E05)
VCL_4096_B_VA = 0x11EE1742C  # mov w6, #4096 (0x52820006)

# Layer 4: HEVC 10-bit 4:2:0 LongGOP DESCs (desc_va, slices)
UHD4K_48_50_60P_DESCS = [
    (0x11D560DA0, 2), (0x11D560E00, 3), (0x11D560C20, 2),  # 59.94p (200M 2-sl, 3-sl, 113M)
    (0x11D560260, 2), (0x11D5602C0, 3), (0x11D5600E0, 2),  # 50.00p (200M 2-sl, 3-sl, 113M)
    (0x11D55F5A0, 2), (0x11D55F540, 1),                    # 48.00p (2-sl, 1-sl)
    (0x11D55F7E0, 2), (0x11D55F780, 1),                    # 47.95p (2-sl, 1-sl)
]
UHD4K_24_25_30P_DESCS = [
    (0x11D55EF40, 2), (0x11D55F000, 3),  # 29.97p
    (0x11D55DE60, 2), (0x11D55DEC0, 3),  # 25.00p
    (0x11D55D1A0, 2), (0x11D55D200, 3),  # 24.00p
    (0x11D55C6C0, 2), (0x11D55C720, 3),  # 23.98p
]
C4K_48_50_60P_DESCS = [
    (0x11D564460, 2), (0x11D5644C0, 3),  # 59.94p
    (0x11D5640A0, 2), (0x11D564100, 3),  # 50.00p
    (0x11D563BC0, 2), (0x11D563B60, 1),  # 48.00p
    (0x11D563E00, 2), (0x11D563DA0, 1),  # 47.95p
]
C4K_24_25_30P_DESCS = [
    (0x11D5638C0, 2), (0x11D563920, 3),  # 29.97p
    (0x11D563560, 2), (0x11D5635C0, 3),  # 25.00p
    (0x11D563200, 2), (0x11D563260, 3),  # 24.00p
    (0x11D562E40, 2), (0x11D562EA0, 3),  # 23.98p
]
OG6K_24_25_30P_DESCS = [
    (0x11D569020, 2),  # 29.97p
    (0x11D568FC0, 2),  # 25.00p
    (0x11D568F60, 2),  # 24.00p
    (0x11D568F00, 2),  # 23.98p
]

# Layer 4: HEVC TILE Table Entries (entry_va, rects_va, wh_va)
TILE_4K_2T_4R    = (0x11D627918, 0x11D630348, 0x11D6329A0)  # 2-col 4-row
TILE_4K_1T_4R    = (0x11D627878, 0x11D62F628, 0x11D632F60)  # 1-col 4-row 1-sl
TILE_4K_1T_8R    = (0x11D627F58, 0x11D62FB28, 0x11D632F60)  # 1-col 8-row 2-sl
TILE_4K_1T_6R    = (0x11D628318, 0x11D62FBC8, 0x11D632F60)  # 1-col 6-row 3-sl

TILE_C4K_2T_4R   = (0x11D627CD8, 0x11D630708, 0x11D632AA0)  # 2-col 4-row
TILE_C4K_1T_8R   = (0x11D6281D8, 0x11D62FC68, 0x11D632FE0)  # 1-col 8-row 2-sl
TILE_C4K_1T_8RB  = (0x11D628228, 0x11D62F768, 0x11D632FE0)  # 1-col 8-row 1-sl
TILE_C4K_1T_6R   = (0x11D628278, 0x11D62FDA8, 0x11D632FE0)  # 1-col 6-row 3-sl

TILE_6KOG_2T_4R  = (0x11D627E18, 0x11D6317E8, 0x11D632E60)  # 2-col 4-row 5952x3968
TILE_CS6K_ROWS4  = 0x11D62E8CA                              # native stock (4, 20, 20, 19, 0) for h=2512!

# FHD 100/120p HEVC 10-bit 4:2:0 LongGOP DESCs (f5=4, 144M, 2-slice) & 1-col 4-row TILEs
FHD_HFR_DESCS = [
    (0x11D5509C0, 2), (0x11D550C00, 2), (0x11D550DE0, 2),
    (0x11D5578C0, 2), (0x11D5579E0, 2),
]
TILE_FHD_1T_4RA  = (0x11D6276E8, 0x11D62F128, 0x11D632980)  # 1-col 4-row 1-sl
TILE_FHD_1T_4RC  = (0x11D628408, 0x11D62F128, 0x11D632980)  # 1-col 4-row 1-sl
TILE_FHD_1T_4RB  = (0x11D627EB8, 0x11D62F8A8, 0x11D632980)  # 1-col 4-row 2-sl (FHD 100/120p)
TILE_FHD_1T_4RD  = (0x11D6286D8, 0x11D62F8A8, 0x11D632980)  # 1-col 4-row 2-sl (FHD 100/120p)
VCL_FHD_W_VAS    = (0x11EE17248, 0x11EE172F0, 0x11EE1731C, 0x11EE17458)  # mov w6, #1920 (0x5280F006)
VCL_FHD_H_VAS    = (0x11EE17254, 0x11EE17328, 0x11EE17350, 0x11EE17444)  # mov w5, #1088 (0x52808805)

# Layer 5: True Live View Aspect Chain (B25 2.4.1 Silicon-Proven Mechanism)
LV_ASPECT_16_9_VA = 0x11E3E1798
LV_MATCH_16_9_VA  = 0x11E3D7814
LV_MATCH_17_9_VA  = 0x11E3D7820
LV_POOL_16_9_VAS  = (0x11CA86E88, 0x11CA88A50, 0x11CA92E00, 0x11CA968E0, 0x11CB953E0, 0x11CBA9708)
LV_POOL_17_9_VAS  = (0x11CC62DC0,)
LV_ENUM_C4K_W_VA  = 0x11CC85D6C  # mov w0, #256 (0x52802000)
LV_ENUM_C4K_H_VA  = 0x11CC85D74  # mov w0, #135 (0x528010E0)
LV_ENUM_169_W_VA  = 0x11CC85DC4  # mov w0, #16  (0x52800200)
LV_ENUM_169_H_VA  = 0x11CC85DCC  # mov w0, #9   (0x52800120)
LV_LB_WRAP_BASE   = 0x11CC5FA74  # 13-insn in-place remap inside disp_letterbox_wrapper


def _enc_movz(rd: int, imm16: int) -> int:
    return 0x52800000 | ((imm16 & 0xFFFF) << 5) | (rd & 31)


def _enc_movk64_32(rd: int, imm16: int) -> int:
    return 0xF2C00000 | ((imm16 & 0xFFFF) << 5) | (rd & 31)


def _balanced_ctu_rows(h: int, n_rows: int) -> List[int]:
    ctu_h = (h + 31) // 32
    q, rem = divmod(ctu_h, n_rows)
    return [n_rows] + [q + (1 if i < rem else 0) for i in range(n_rows - 1)]


def _u16_ops(va: int, vals: List[int]) -> List[Tuple[str, int, int, Optional[int]]]:
    """Write u16 array + trailing 0 terminator to scratch RAM."""
    arr = list(vals) + [0]
    return [("u16", va + i * 2, v, None) for i, v in enumerate(arr)]


def _ptr64_ops(va: int, target: int, exp: Optional[int] = None) -> List[Tuple[str, int, int, Optional[int]]]:
    e_lo = (exp & 0xFFFFFFFF) if exp is not None else None
    e_hi = ((exp >> 32) & 0xFFFFFFFF) if exp is not None else None
    return [("u32", va, target & 0xFFFFFFFF, e_lo), ("u32", va + 4, (target >> 32) & 0xFFFFFFFF, e_hi)]


def _tile_fhd_upgrade_2col_ops(w: int, h: int, w0: int, w1: int) -> List[Tuple[str, int, int, Optional[int]]]:
    """Upgrade all 4 FHD HFR TILE entries (4RA/B/C/D) from 1-col to 2-col 4-row (2-core parallel HEVC).

    Builds complete 2-col cols/rows/RECTS/WH in SCR_CTU_BASE (matching TILE_4K_2T_4R & TILE_6KOG_2T_4R
    byte-for-byte) and redirects TILE_FHD_1T_4RA/B/C/D pointers with stock-value assertions.
    """
    assert w0 + w1 == w and w0 % 32 == 0 and w1 % 32 == 0, f"2-col split invalid: {w0}+{w1} != {w}"
    ops: List[Tuple[str, int, int, Optional[int]]] = []
    # 1) Scratch 2-col CTU col array [2, w0//32, 0] + 4-row balanced CTU row array
    ops.extend(_u16_ops(SCR_FHD_COLS2_VA, [2, w0 // 32]))
    ops.extend(_u16_ops(SCR_FHD_ROWS4_VA, _balanced_ctu_rows(h, 4)))
    # 2) Scratch 2-col RECTS (20 u32s = 80B, identical layout to TILE_4K_2T_4R @0x11D630348 & TILE_6KOG_2T_4R @0x11D6317E8)
    rects = [
        2, 0, 0, 0, 0, 0, w0, h, w, h,
        0, 2, 0, 0, w0, 0, w1, h, w, h,
    ]
    for i, val in enumerate(rects):
        ops.append(("u32", SCR_FHD_2T_RECTS_VA + i * 4, val, None))
    # 3) Scratch 2-col WH array (8 u32s = 32B, identical layout to 0x11D6329A0 & 0x11D632E60)
    wh_arr = [w0, h, w1, h, 0, 0, 0, 0]
    for i, val in enumerate(wh_arr):
        ops.append(("u32", SCR_FHD_2T_WH_VA + i * 4, val, None))
    # 4) Patch all 4 FHD HFR TILE entries in place (verified against P06 stock pointers!)
    fhd_entries = [
        # (entry_va, exp_row_ptr, exp_f28_ptr, exp_rects_ptr)
        (TILE_FHD_1T_4RA[0], 0x11D62EE76, 0x11D51DD10, 0x11D62F128),
        (TILE_FHD_1T_4RB[0], 0x11D62EEB8, 0x11D51DD1A, 0x11D62F8A8),
        (TILE_FHD_1T_4RC[0], 0x11D62EEB8, 0x11D51DD10, 0x11D62F128),
        (TILE_FHD_1T_4RD[0], 0x11D62EE76, 0x11D51DD1A, 0x11D62F8A8),
    ]
    for eva, exp_row, exp_f28, exp_rects in fhd_entries:
        ops.extend(_ptr64_ops(eva + 0x00, SCR_FHD_COLS2_VA,    exp=0x11D62DF40))
        ops.extend(_ptr64_ops(eva + 0x08, SCR_FHD_ROWS4_VA,    exp=exp_row))
        ops.extend(_ptr64_ops(eva + 0x10, 0x11D63285A,         exp=0x11D632850))  # 1-col -> 2-col
        ops.extend(_ptr64_ops(eva + 0x20, 0x11D51DCFA,         exp=0x11D51DCF0))  # 1-col -> 2-col
        if exp_f28 != 0x11D51DD10:
            ops.extend(_ptr64_ops(eva + 0x28, 0x11D51DD10,     exp=exp_f28))      # 2-vslice -> 2-col
        ops.extend(_ptr64_ops(eva + 0x40, SCR_FHD_2T_RECTS_VA, exp=exp_rects))
        ops.extend(_ptr64_ops(eva + 0x48, SCR_FHD_2T_WH_VA,    exp=0x11D632980))
    return ops


def _crop_ops(vas: List[int], w: int, h: int) -> List[Tuple[str, int, int, Optional[int]]]:
    out = []
    for va in vas:
        out.append(("u32", va, w, None))
        out.append(("u32", va + 4, h, None))
    return out


def _desc_ops(descs: List[Tuple[int, int]], w: int, h: int) -> List[Tuple[str, int, int, Optional[int]]]:
    mb_w = w >> 4
    mb_h = (h + 15) >> 4
    out = []
    for dva, slices in descs:
        if slices == 1:
            s0, s1, mbs = mb_h, 0, 0
        elif slices == 3:
            s0 = mb_h // 3
            s1 = s0
            mbs = mb_w * s0
        else:
            s0 = mb_h // 2
            s1 = mb_h - s0
            mbs = mb_w * s0
        out.extend([
            ("u32", dva + 0x04, w, None),
            ("u32", dva + 0x08, h, None),
            ("u32", dva + 0x40, s0, None),
            ("u32", dva + 0x48, s1, None),
            ("u32", dva + 0x4C, mbs, None),
        ])
    return out


def _tile2_ops(entry_tuple, w: int, h: int, w0: int, w1: int,
               scr_cols: Optional[int] = None, scr_rows4: Optional[int] = None,
               stock_rows4: Optional[int] = None) -> List[Tuple[str, int, int, Optional[int]]]:
    eva, rva, wva = entry_tuple
    ops = [
        ("u32", rva + 0x18, w0, None), ("u32", rva + 0x1C, h, None),
        ("u32", rva + 0x20, w, None),  ("u32", rva + 0x24, h, None),
        ("u32", rva + 0x38, w0, None), ("u32", rva + 0x40, w1, None),
        ("u32", rva + 0x44, h, None),  ("u32", rva + 0x48, w, None),
        ("u32", rva + 0x4C, h, None),
        ("u32", wva + 0x00, w0, None), ("u32", wva + 0x04, h, None),
        ("u32", wva + 0x08, w1, None), ("u32", wva + 0x0C, h, None),
    ]
    if scr_cols is not None:
        ops.extend(_u16_ops(scr_cols, [2, w0 // 32]))
        ops.extend(_ptr64_ops(eva + 0x00, scr_cols))
    if stock_rows4 is not None:
        ops.extend(_ptr64_ops(eva + 0x08, stock_rows4))
    elif scr_rows4 is not None:
        ops.extend(_u16_ops(scr_rows4, _balanced_ctu_rows(h, 4)))
        ops.extend(_ptr64_ops(eva + 0x08, scr_rows4))
    return ops


def _tile1_1sl_ops(entry_tuple, w: int, h: int, n_rows: int, scr_rows: int):
    eva, rva, wva = entry_tuple
    ops = [
        ("u32", rva + 0x18, w, None), ("u32", rva + 0x1C, h, None),
        ("u32", rva + 0x20, w, None), ("u32", rva + 0x24, h, None),
        ("u32", wva + 0x00, w, None), ("u32", wva + 0x04, h, None),
    ]
    ops.extend(_u16_ops(scr_rows, _balanced_ctu_rows(h, n_rows)))
    ops.extend(_ptr64_ops(eva + 0x08, scr_rows))
    return ops


def _tile1_2sl_ops(entry_tuple, w: int, h: int, scr_rows: int, n_rows: int = 8):
    eva, rva, wva = entry_tuple
    rows = _balanced_ctu_rows(h, n_rows)
    half = n_rows // 2
    s0_h = sum(rows[1:1 + half]) * 32
    s1_h = h - s0_h
    ops = [
        ("u32", rva + 0x18, w, None), ("u32", rva + 0x1C, s0_h, None),
        ("u32", rva + 0x20, w, None), ("u32", rva + 0x24, h, None),
        ("u32", rva + 0x3C, s0_h, None), ("u32", rva + 0x40, w, None),
        ("u32", rva + 0x44, s1_h, None), ("u32", rva + 0x48, w, None),
        ("u32", rva + 0x4C, h, None),
        ("u32", wva + 0x00, w, None), ("u32", wva + 0x04, h, None),
    ]
    ops.extend(_u16_ops(scr_rows, rows))
    ops.extend(_ptr64_ops(eva + 0x08, scr_rows))
    return ops


def _tile1_3sl_ops(entry_tuple, w: int, h: int, scr_rows6: int):
    eva, rva, wva = entry_tuple
    rows6 = _balanced_ctu_rows(h, 6)
    s0_h = sum(rows6[1:3]) * 32
    s1_h = sum(rows6[3:5]) * 32
    s2_y = s0_h + s1_h
    s2_h = h - s2_y
    ops = [
        ("u32", rva + 0x18, w, None), ("u32", rva + 0x1C, s0_h, None),
        ("u32", rva + 0x20, w, None), ("u32", rva + 0x24, h, None),
        ("u32", rva + 0x3C, s0_h, None), ("u32", rva + 0x40, w, None),
        ("u32", rva + 0x44, s1_h, None), ("u32", rva + 0x48, w, None),
        ("u32", rva + 0x4C, h, None),
        ("u32", rva + 0x64, s2_y, None), ("u32", rva + 0x68, w, None),
        ("u32", rva + 0x6C, s2_h, None), ("u32", rva + 0x70, w, None),
        ("u32", rva + 0x74, h, None),
        ("u32", wva + 0x00, w, None), ("u32", wva + 0x04, h, None),
    ]
    ops.extend(_u16_ops(scr_rows6, rows6))
    ops.extend(_ptr64_ops(eva + 0x08, scr_rows6))
    return ops


def _lv_aspect_ops(asp_w: int, asp_h: int, c4k_w: Optional[int] = None, c4k_h: Optional[int] = None,
                   route_xpan: bool = False, route_3_2: bool = False, remap_3_2: bool = False):
    cw = c4k_w if c4k_w is not None else asp_w
    ch = c4k_h if c4k_h is not None else asp_h
    ops: List[Tuple[str, int, int, Optional[int]]] = [
        ("u32", LV_ASPECT_16_9_VA, asp_w, 16),
        ("u32", LV_ASPECT_16_9_VA + 4, asp_h, 9),
        ("u16", LV_MATCH_16_9_VA, asp_w, 16),
        ("u16", LV_MATCH_16_9_VA + 2, asp_h, 9),
        ("u16", LV_MATCH_17_9_VA, cw, 256),
        ("u16", LV_MATCH_17_9_VA + 2, ch, 135),
    ]
    if route_xpan:
        ops.append(("u16", LV_MATCH_16_9_VA + 4, 0x0900, 0x0300))
        ops.append(("u16", LV_MATCH_17_9_VA + 4, 0x0900, 0x0600))
    elif route_3_2:
        ops.append(("u16", LV_MATCH_16_9_VA + 4, 0x0200, 0x0300))
    for pva in LV_POOL_16_9_VAS:
        ops.append(("u32", pva, asp_w, 16))
        ops.append(("u32", pva + 4, asp_h, 9))
    for pva in LV_POOL_17_9_VAS:
        ops.append(("u32", pva, cw, 256))
        ops.append(("u32", pva + 4, ch, 135))
    # Candidate 1: aspect_enum_to_wh (0x11CC85D6C..CC)
    ops.extend([
        ("u32", LV_ENUM_C4K_W_VA, _enc_movz(0, cw),    0x52802000),
        ("u32", LV_ENUM_C4K_H_VA, _enc_movz(0, ch),    0x528010E0),
        ("u32", LV_ENUM_169_W_VA, _enc_movz(0, asp_w), 0x52800200),
        ("u32", LV_ENUM_169_H_VA, _enc_movz(0, asp_h), 0x52800120),
    ])
    # Candidate 2: disp_letterbox_wrapper (0x11CC5FA74..AA4) 13-insn in-place hook (proven on S5II 2.4.1!)
    # When remap_3_2=True (cs6k_25p on 6K OG 3:2 slot), slot 1 remaps incoming (2<<32)|3 (3:2) -> asp_w:asp_h!
    m1_w, m1_h = (3, 2) if remap_3_2 else (16, 9)
    lb_stock = [
        0x90000004, 0xF9457C86, 0x90000004, 0xF9458084, 0xB9400485, 0xB9400084,
        0xA90107E2, 0xB94000C8, 0x1B087CA5, 0xF94000C7, 0xB94004C6, 0x1B067C84, 0x6B0400BF,
    ]
    lb_patch = [
        _enc_movz(4, m1_w),        # +00: mov w4, #16 (or #3 for 6K OG)
        _enc_movk64_32(4, m1_h),   # +04: movk x4, #9 (or #2), lsl #32
        0xEB04005F,                # +08: cmp x2, x4
        0x54000061,                # +0C: b.ne +12 (+0x18)
        _enc_movz(2, asp_w),       # +10: mov w2, #asp_w
        _enc_movk64_32(2, asp_h),  # +14: movk x2, #asp_h, lsl #32
        _enc_movz(4, 256),         # +18: mov w4, #256
        _enc_movk64_32(4, 135),    # +1C: movk x4, #135, lsl #32
        0xEB04005F,                # +20: cmp x2, x4
        0x54000061,                # +24: b.ne +12 (+0x30)
        _enc_movz(2, cw),          # +28: mov w2, #cw
        _enc_movk64_32(2, ch),     # +2C: movk x2, #ch, lsl #32
        0x14000010,                # +30: b +64 (0x11CC5FAE4 -> bl calc_letterbox_rect)
    ]
    for i, (stk, pat) in enumerate(zip(lb_stock, lb_patch)):
        ops.append(("u32", LV_LB_WRAP_BASE + i * 4, pat, stk))
    return ops


def _uhd4k_code_ops(w: int, h: int, lv_w: Optional[int] = None, lv_h: Optional[int] = None):
    ops = [
        ("u32", 0x11C78441C, _enc_movz(0, w),  0x5281E000),
        ("u32", 0x11C784424, _enc_movz(0, h),  0x52810E00),
        ("u32", 0x11CA8E124, _enc_movz(0, w),  0x5281E000),
        ("u32", 0x11CA8E12C, _enc_movz(0, h),  0x52810E00),
        ("u32", 0x11CA919EC, _enc_movz(0, h),  0x52810E00),
        ("u32", 0x11CA919F0, _enc_movz(1, w),  0x5281E001),
        ("u32", 0x11CA95A64, _enc_movz(0, h),  0x52810E00),
        ("u32", 0x11CA95A68, _enc_movz(1, w),  0x5281E001),
        ("u32", 0x11CBEA78C, _enc_movz(24, h), 0x52810E18),
        ("u32", 0x11CBEA790, _enc_movz(23, w), 0x5281E017),
        ("u32", 0x11CBEA838, _enc_movz(0, w),  0x5281E000),
        ("u32", 0x11CBEA840, _enc_movz(0, h),  0x52810E00),
        ("u32", 0x11CBEC8B8, _enc_movz(0, w),  0x5281E000),
        ("u32", 0x11CBEC8C0, _enc_movz(0, h),  0x52810E00),
        # P09 Venus VCL sizing switch (BOTH A & B branches!)
        ("u32", VCL_3840_A_VA, _enc_movz(6, w), 0x5281E006),
        ("u32", VCL_2160_A_VA, _enc_movz(5, h), 0x52810E05),
        ("u32", VCL_3840_B_VA, _enc_movz(6, w), 0x5281E006),
        ("u32", VCL_2160_B_VA, _enc_movz(5, h), 0x52810E05),
    ]
    if lv_w is not None:
        ops.append(("u32", 0x11CA8E134, _enc_movz(0, lv_w), 0x5280F000))
    if lv_h is not None:
        ops.append(("u32", 0x11CA8E13C, _enc_movz(0, lv_h), 0x52808700))
    return ops


def _c4k_code_ops(w: int, h: int, lv_h: Optional[int] = None):
    ops = [
        ("u32", 0x11C784468, _enc_movz(0, w),  0x52820000),
        ("u32", 0x11C784470, _enc_movz(0, h),  0x52810E00),
        ("u32", 0x11CA8E0CC, _enc_movz(0, w),  0x52820000),
        ("u32", 0x11CA8E0D4, _enc_movz(0, h),  0x52810E00),
        ("u32", 0x11CBEA6C0, _enc_movz(24, h), 0x52810E18),
        ("u32", 0x11CBEA6C4, _enc_movz(23, w), 0x52820017),
        ("u32", VCL_4096_B_VA, _enc_movz(6, w), 0x52820006),
    ]
    if lv_h is not None:
        ops.append(("u32", 0x11CA8E0E4, _enc_movz(0, lv_h), 0x52807E80))
    return ops


def _build_3kog(w: int, h: int, w0: int, w1: int, with_lv: bool):
    ops = []
    # Layer 1: APS-C 4K 48/50/60p LUT slots -> 0x08 (3052x2034 12-bit 2x2 binning!)
    for slot in LUT_SLOTS_APSC_4K60:
        ops.append(("u32", LUT_DRV_BASE + slot * 4, DRV_3K_OG_12B, DRV_APSC_4K60))
    # Layer 2: ISP Crop -> Full-Frame 3:2 (5952x3968)
    ops.extend(_crop_ops(ISP_CROP_3KOG_APSC_VAS + ISP_CROP_FF_16_9_VAS, 5952, 3968))
    # Layer 3: All 6 P06 UHD dim/scaler sites + P09 VCL switch
    ops.extend(_uhd4k_code_ops(w, h, lv_w=1620, lv_h=1080))
    # Layer 4: UHD 4K 48/50/60p HEVC DESCs + ALL 4 TILE variants (2-col 4r, 1-col 8r 2-sl, 1-col 6r 3-sl, 1-col 4r 1-sl)
    ops.extend(_desc_ops(UHD4K_48_50_60P_DESCS, w, h))
    ops.extend(_tile2_ops(TILE_4K_2T_4R, w, h, w0, w1, scr_cols=SCR_4K_COLS_VA, scr_rows4=SCR_4K_ROWS4_VA))
    ops.extend(_tile1_2sl_ops(TILE_4K_1T_8R, w, h, SCR_4K_ROWS8_VA, n_rows=8))
    ops.extend(_tile1_3sl_ops(TILE_4K_1T_6R, w, h, SCR_4K_ROWS6_VA))
    ops.extend(_tile1_1sl_ops(TILE_4K_1T_4R, w, h, 4, SCR_4K_ROWS4_VA))
    # Layer 5: True 3:2 Live View
    if with_lv:
        ops.extend(_lv_aspect_ops(3, 2, route_3_2=True))
    return ops


def _build_cs4k(crop_uhd, crop_c4k, h_uhd: int, h_c4k: int, lv_h: int, asp_uhd, asp_c4k,
                high_fps: bool, with_lv: bool):
    ops = []
    # Layer 1: For 48/50/60p, switch APS-C 4K60 LUT -> 0x0C (6064x2360 11-bit full-width!)
    if high_fps:
        for slot in LUT_SLOTS_APSC_4K60:
            ops.append(("u32", LUT_DRV_BASE + slot * 4, DRV_6K_SCOPE_11B, DRV_APSC_4K60))
    # Layer 2: ISP Crop (UHD 16:9 + C4K 17:9 + B25 hardcoded C4K bypass!)
    ops.extend(_crop_ops(ISP_CROP_XPAN_16_9_VAS + ISP_CROP_FF_16_9_VAS, *crop_uhd))
    ops.extend(_crop_ops(ISP_CROP_XPAN_C4K_VAS + ISP_CROP_FF_17_9_VAS, *crop_c4k))
    ops.append(("u32", CROP_C4K_W_VA, _enc_movz(0, crop_c4k[0]), 0x52820400))
    ops.append(("u32", CROP_C4K_H_VA, _enc_movz(0, crop_c4k[1]), 0x52811000))
    # Layer 3: All 6 P06 UHD + C4K dim/scaler sites + P09 VCL switch
    ops.extend(_uhd4k_code_ops(3840, h_uhd, lv_h=lv_h))
    ops.extend(_c4k_code_ops(4096, h_c4k, lv_h=lv_h))
    # Layer 4: DESCs + ALL TILE entries
    u_descs = UHD4K_48_50_60P_DESCS if high_fps else UHD4K_24_25_30P_DESCS
    c_descs = C4K_48_50_60P_DESCS if high_fps else C4K_24_25_30P_DESCS
    ops.extend(_desc_ops(u_descs, 3840, h_uhd))
    ops.extend(_desc_ops(c_descs, 4096, h_c4k))
    ops.extend(_tile2_ops(TILE_4K_2T_4R, 3840, h_uhd, 1920, 1920, scr_rows4=SCR_4K_ROWS4_VA))
    ops.extend(_tile1_2sl_ops(TILE_4K_1T_8R, 3840, h_uhd, SCR_4K_ROWS8_VA, n_rows=8))
    ops.extend(_tile1_3sl_ops(TILE_4K_1T_6R, 3840, h_uhd, SCR_4K_ROWS6_VA))
    ops.extend(_tile1_1sl_ops(TILE_4K_1T_4R, 3840, h_uhd, 4, SCR_4K_ROWS4_VA))
    ops.extend(_tile2_ops(TILE_C4K_2T_4R, 4096, h_c4k, 2048, 2048, scr_rows4=SCR_C4K_ROWS4_VA))
    ops.extend(_tile1_2sl_ops(TILE_C4K_1T_8R, 4096, h_c4k, SCR_C4K_ROWS8_VA, n_rows=8))
    ops.extend(_tile1_1sl_ops(TILE_C4K_1T_8RB, 4096, h_c4k, 8, SCR_C4K_ROWS8_VA))
    ops.extend(_tile1_3sl_ops(TILE_C4K_1T_6R, 4096, h_c4k, SCR_C4K_ROWS6_VA))
    # Layer 5: True CinemaScope Live View
    if with_lv:
        ops.extend(_lv_aspect_ops(asp_uhd[0], asp_uhd[1], c4k_w=asp_c4k[0], c4k_h=asp_c4k[1], route_xpan=True))
    return ops


def _build_cs6k(with_lv: bool):
    ops = []
    # Layer 2: blk6 col1 = 5952x2512 (already live-proven on S9!)
    ops.extend(_crop_ops([ISP_CROP_BLK6_3_2_VA], 5952, 2512))
    # Layer 3: P06 6K OG dim1 + dim2 (rec + LV)
    ops.extend([
        ("u32", 0x11C7844F8, _enc_movz(0, 2512), 0x5281F000),  # 3968 -> 2512
        ("u32", 0x11CA8E054, _enc_movz(0, 2512), 0x5281F000),  # 3968 -> 2512
        ("u32", 0x11CA8E05C, _enc_movz(0, 1920), 0x5280CA80),  # LV_W 1620 -> 1920
        ("u32", 0x11CA8E064, _enc_movz(0, 810),  0x52808700),  # LV_H 1080 -> 810 (2.37:1)
    ])
    # Layer 4: All 6K OG 23.98/24/25/29.97p DESCs + TILE[23] -> 5952x2512 (2976+2976, native CS6K rows4!)
    ops.extend(_desc_ops(OG6K_24_25_30P_DESCS, 5952, 2512))
    ops.extend(_tile2_ops(TILE_6KOG_2T_4R, 5952, 2512, 2976, 2976,
                          scr_cols=SCR_4K_COLS_VA, stock_rows4=TILE_CS6K_ROWS4))
    # Layer 5: True 2.37:1 Live View (6K OG enters disp_letterbox_wrapper with 3:2 -> remap 3:2 -> 64:27!)
    if with_lv:
        ops.extend(_lv_aspect_ops(64, 27, c4k_w=64, c4k_h=27, route_xpan=True, remap_3_2=True))
    return ops


def _build_fhd_hfr_og(drv: int, w: int, h: int, timing_row_va: Optional[int], timing_ptr_va: Optional[int],
                      synth_timing_u32: Optional[List[int]], with_lv: bool,
                      crop_wh: Tuple[int, int] = (5952, 3968),
                      lv_asp: Tuple[int, int] = (3, 2), route_xpan: bool = False,
                      timing_fps: int = 10000, timing_row_exp_drv: int = 0x02,
                      timing_row_exp_fps: Optional[int] = None, timing_row_exp_ptr: Optional[int] = None,
                      desc_level: Optional[int] = None, desc_bitrate: Optional[Tuple[int, int]] = None,
                      tile_2col: Optional[Tuple[int, int]] = None):
    """Build 6-layer FHD HFR (100/120p) mode (2K/3K OG, 3K 16:9, 3K/4.6K/6K CinemaScope) riding FHD 100/120p HEVC 4:2:0."""
    ops = []
    # Layer 1a: Master Sensor-Mode LUT (FHD HFR slots [49,52]=0x11, [50]=0x18 (PAL FF 100p!), [53,54]=0x17 -> drv)
    for idx in LUT_SLOTS_FHD_HFR:
        exp_drv = 0x11 if idx in (49, 52) else (0x18 if idx == 50 else 0x17)
        ops.append(("u32", LUT_DRV_BASE + idx * 4, drv, exp_drv))
    # Layer 1b: Optional HFR Sensor Timing Row (+ optional synthesized timing block in scratch RAM)
    if timing_row_va is not None and timing_ptr_va is not None:
        if synth_timing_u32 is not None:
            for i, word in enumerate(synth_timing_u32):
                ops.append(("u32", timing_ptr_va + i * 4, word, None))
        ops.append(("u32", timing_row_va + 0, drv, timing_row_exp_drv))
        ops.append(("u32", timing_row_va + 4, timing_fps, timing_row_exp_fps))
        ops.extend(_ptr64_ops(timing_row_va + 8, timing_ptr_va, exp=timing_row_exp_ptr))
    # Layer 2: ISP Crop Table -> blk1 (ALL 7 cols) + FF 16:9 + blk2/5
    # PLUS DC-S9 hardcoded FHD 6000x3368 exits in calc_crop_wh (0x11CBE9F20):
    #   - 0x11CBEA68C/694: primary FF FHD exit (b1=1 -> [sp,#0x78]=1, [sp,#0x98]!=1)
    #   - 0x11CBEA654/65C: slot 50 (0x32, PAL FF 100p) explicit override (0x11CBEA55C: cmp w0,#0x32)
    # NOTE: NEVER patch 0x11CBEAB90/BB0 (mov w2,#6000 / mov w1,#3368) — those are identity
    # multipliers (*6000/6000 and *3368/3368) applied to ISP_CROP[blk0] when [sp,#0x98]==1!
    cw, ch = crop_wh
    # 硬门：裁切比例必须与声明的画幅一致，且必须是 4 的倍数（Bayer/缩放器对齐）。
    # E5(5952x3306 vs 16:9) 与 E11(5952x3312 vs 16:9) 都违反了这一条 —— 这就是它们出噪点的根因之一。
    _cr = cw / ch
    _ar = lv_asp[0] / lv_asp[1]
    assert abs(_cr - _ar) < 0.002, "crop %dx%d (%.4f) 与 lv_asp %d:%d (%.4f) 比例不一致" % (cw, ch, _cr, lv_asp[0], lv_asp[1], _ar)
    assert cw % 4 == 0 and ch % 4 == 0, "crop %dx%d 必须是 4 的倍数" % (cw, ch)
    ops.extend(_crop_ops(ISP_CROP_GRP1_VAS + ISP_CROP_FF_16_9_VAS + ISP_CROP_3KOG_APSC_VAS, cw, ch))
    ops.extend([
        ("u32", 0x11CBEA68C, _enc_movz(0, cw), 0x5282EE00),  # FHD main crop_w: mov w0, #6000 -> cw
        ("u32", 0x11CBEA694, _enc_movz(0, ch), 0x5281A500),  # FHD main crop_h: mov w0, #3368 -> ch
        ("u32", 0x11CBEA654, _enc_movz(0, cw), 0x5282EE00),  # slot 50 (0x32) crop_w: mov w0, #6000 -> cw
        ("u32", 0x11CBEA65C, _enc_movz(0, ch), 0x5281A500),  # slot 50 (0x32) crop_h: mov w0, #3368 -> ch
    ])
    # Layer 3a: P06 FHD Dim / Scaler Sites
    ops.extend([
        ("u32", 0x11C784408, _enc_movz(0, w),  0x5280F000),
        ("u32", 0x11C784410, _enc_movz(0, h),  0x52808700),
        ("u32", 0x11CA8DEE4, _enc_movz(4, w),  0x5280F004),
        ("u32", 0x11CA8DEE8, _enc_movz(0, h),  0x52808700),
        ("u32", 0x11CBEA85C, _enc_movz(24, h), 0x52808718),
        ("u32", 0x11CBEA860, _enc_movz(23, w), 0x5280F017),
    ])
    # Layer 3b: P09 Venus VCL FHD Sizing Switch
    if w != 1920:
        for va in VCL_FHD_W_VAS:
            ops.append(("u32", va, _enc_movz(6, w), 0x5280F006))
    for va in VCL_FHD_H_VAS:
        ops.append(("u32", va, _enc_movz(5, h), 0x52808805))
    # Layer 4: FHD HFR 10-bit HEVC 4:2:0 DESCs (+ optional Level/Bitrate upgrade) + 1-col or 2-col TILEs
    ops.extend(_desc_ops(FHD_HFR_DESCS, w, h))
    if desc_level is not None:
        for dva, _sl in FHD_HFR_DESCS:
            ops.append(("u32", dva + 0x18, desc_level, 51))
    if desc_bitrate is not None:
        bps, maxk = desc_bitrate
        for dva, _sl in FHD_HFR_DESCS:
            ops.append(("u32", dva + 0x2C, bps, 144_000_000))
            ops.append(("u32", dva + 0x30, maxk, 150_000))
    if tile_2col is not None:
        ops.extend(_tile_fhd_upgrade_2col_ops(w, h, tile_2col[0], tile_2col[1]))
    else:
        ops.extend(_tile1_1sl_ops(TILE_FHD_1T_4RA, w, h, 4, SCR_FHD_ROWS4_VA))
        ops.extend(_tile1_1sl_ops(TILE_FHD_1T_4RC, w, h, 4, SCR_FHD_ROWS4_VA))
        ops.extend(_tile1_2sl_ops(TILE_FHD_1T_4RB, w, h, SCR_FHD_ROWS4_VA, n_rows=4))
        ops.extend(_tile1_2sl_ops(TILE_FHD_1T_4RD, w, h, SCR_FHD_ROWS4_VA, n_rows=4))
    # Layer 5: True Live View (opt-in; default --no-lv recommended for hot-write stability)
    if with_lv:
        ops.extend(_lv_aspect_ops(lv_asp[0], lv_asp[1], c4k_w=lv_asp[0], c4k_h=lv_asp[1],
                                  route_xpan=route_xpan, route_3_2=(not route_xpan)))
    return ops


MODES = {
    "24k_og_120p_h374": {
        "title": "[EXP-E1] 2.4K Open Gate 2400x1600 @ 119.88p (drv=0x09 374x2142/ws60, 460 MP/s sensor timing probe)",
        "menu":  "MOV · FHD 119.88p (0x0177) 10-bit HEVC 4:2:0 150M (NTSC; E-Stab OFF; --no-lv)",
        "build": lambda lv: _build_fhd_hfr_og(
            DRV_3K_OG_11B, 2400, 1600, TIMING_ROW_3K120_VA, SCR_TIM_HFR120_VA, TIMING_3K120_H374_U32, lv,
            crop_wh=(5952, 3968), lv_asp=(3, 2), route_xpan=False,
            timing_fps=11988, timing_row_exp_drv=0x09, timing_row_exp_fps=11988, timing_row_exp_ptr=0x11E3EC1D8,
        ),
    },
    "3kog_120p_h374": {
        "title": "[EXP-E2] 3K Open Gate 2880x1920 @ 119.88p (drv=0x09 374x2142/ws60 V-blank safe, 1-col L5.2, 663 MP/s)",
        "menu":  "MOV · FHD 119.88p (0x0177) 10-bit HEVC 4:2:0 150M (NTSC; E-Stab OFF; --no-lv)",
        "build": lambda lv: _build_fhd_hfr_og(
            DRV_3K_OG_11B, 2880, 1920, TIMING_ROW_3K120_VA, SCR_TIM_HFR120_VA, TIMING_3K120_H374_U32, lv,
            crop_wh=(5952, 3968), lv_asp=(3, 2), route_xpan=False,
            timing_fps=11988, timing_row_exp_drv=0x09, timing_row_exp_fps=11988, timing_row_exp_ptr=0x11E3EC1D8,
            desc_level=52,
        ),
    },
    "3kog_120p_h384": {
        "title": "[EXP-E3] 3K Open Gate 2880x1920 @ 119.88p (drv=0x09 384x2086/ws58 H-blank safe, 1-col L5.2, 663 MP/s)",
        "menu":  "MOV · FHD 119.88p (0x0177) 10-bit HEVC 4:2:0 150M (NTSC; E-Stab OFF; --no-lv)",
        "build": lambda lv: _build_fhd_hfr_og(
            DRV_3K_OG_11B, 2880, 1920, TIMING_ROW_3K120_VA, SCR_TIM_HFR120_VA, TIMING_3K120_H384_U32, lv,
            crop_wh=(5952, 3968), lv_asp=(3, 2), route_xpan=False,
            timing_fps=11988, timing_row_exp_drv=0x09, timing_row_exp_fps=11988, timing_row_exp_ptr=0x11E3EC1D8,
            desc_level=52,
        ),
    },
    "3kog_120p_2t": {
        "title": "[EXP-E4] 3K Open Gate 2880x1920 @ 119.88p (drv=0x09 374x2142/ws60, 2-col 1440+1440 L5.2 200M, 331 MP/s/core)",
        "menu":  "MOV · FHD 119.88p (0x0177) 10-bit HEVC 4:2:0 150M (NTSC; E-Stab OFF; --no-lv)",
        "build": lambda lv: _build_fhd_hfr_og(
            DRV_3K_OG_11B, 2880, 1920, TIMING_ROW_3K120_VA, SCR_TIM_HFR120_VA, TIMING_3K120_H374_U32, lv,
            crop_wh=(5952, 3968), lv_asp=(3, 2), route_xpan=False,
            timing_fps=11988, timing_row_exp_drv=0x09, timing_row_exp_fps=11988, timing_row_exp_ptr=0x11E3EC1D8,
            desc_level=52, desc_bitrate=(192_000_000, 200_000), tile_2col=(1440, 1440),
        ),
    },
    "3k169_120p_stock": {
        "title": "[EXP-E5] 3K 16:9 2880x1600 @ 119.88p (drv=0x09 STOCK 455x1760/ws62 untouched!, 1-col L5.2, 552 MP/s)",
        "menu":  "MOV · FHD 119.88p (0x0177) 10-bit HEVC 4:2:0 150M (NTSC; E-Stab OFF; --no-lv)",
        "build": lambda lv: _build_fhd_hfr_og(
            DRV_3K_OG_11B, 2880, 1600, None, None, None, lv,
            crop_wh=(5952, 3312), lv_asp=(124, 69), route_xpan=False,
            desc_level=52,
        ),
    },
    "3k169_120p_2t": {
        "title": "[EXP-E11] 3K 16:9 2880x1600 @ 119.88p (drv=0x09 STOCK timing untouched, 2-col 1440+1440 L5.2 200M, 552 MP/s)",
        "menu":  "MOV · FHD 119.88p (0x0177) 10-bit HEVC 4:2:0 150M (NTSC; E-Stab OFF; --no-lv)",
        "build": lambda lv: _build_fhd_hfr_og(
            DRV_3K_OG_11B, 2880, 1600, None, None, None, lv,
            crop_wh=(5952, 3312), lv_asp=(124, 69), route_xpan=False,
            desc_level=52, desc_bitrate=(192_000_000, 200_000), tile_2col=(1440, 1440),
        ),
    },
    "3kog_120p_clk96": {
        "title": "[EXP-E18] 3K OG 2880x1920 @ 119.88p (drv=0x09, 时钟保持 96.0MHz, hmax400/vmax2002, 消隐 448px/36行, 1-col)",
        "menu":  "MOV · FHD 119.88p (0x0177) 10-bit HEVC 4:2:0 150M (NTSC; E-Stab OFF; --no-lv)",
        "build": lambda lv: _build_fhd_hfr_og(
            DRV_3K_OG_11B, 2880, 1920, TIMING_ROW_3K120_VA, SCR_TIM_HFR120_VA, TIMING_3K120_CLK96_U32, lv,
            crop_wh=(5952, 3968), lv_asp=(3, 2), route_xpan=False,
            timing_fps=11988, timing_row_exp_drv=0x09, timing_row_exp_fps=11988,
            timing_row_exp_ptr=0x11E3EC1D8,
        ),
    },
    "3kog_120p_clk96_b": {
        "title": "[EXP-E19] 3K OG 2880x1920 @ 119.88p (drv=0x09, 96.0MHz, hmax385/vmax2080, 消隐 208px/192行 平衡解, 1-col)",
        "menu":  "MOV · FHD 119.88p (0x0177) 10-bit HEVC 4:2:0 150M (NTSC; E-Stab OFF; --no-lv)",
        "build": lambda lv: _build_fhd_hfr_og(
            DRV_3K_OG_11B, 2880, 1920, TIMING_ROW_3K120_VA, SCR_TIM_HFR120_VA, TIMING_3K120_CLK96B_U32, lv,
            crop_wh=(5952, 3968), lv_asp=(3, 2), route_xpan=False,
            timing_fps=11988, timing_row_exp_drv=0x09, timing_row_exp_fps=11988,
            timing_row_exp_ptr=0x11E3EC1D8,
        ),
    },
    "3kog_120p_clk115": {
        "title": "[EXP-E17] 3K OG 2880x1920 @ 119.88p (drv=0x09, 时钟 96->115.2MHz, hmax448/vmax2145, 消隐 1216px/322行 与已验证100p同级, 1-col)",
        "menu":  "MOV · FHD 119.88p (0x0177) 10-bit HEVC 4:2:0 150M (NTSC; E-Stab OFF; --no-lv)",
        "build": lambda lv: _build_fhd_hfr_og(
            DRV_3K_OG_11B, 2880, 1920, TIMING_ROW_3K120_VA, SCR_TIM_HFR120_VA, TIMING_3K120_CLK115_U32, lv,
            crop_wh=(5952, 3968), lv_asp=(3, 2), route_xpan=False,
            timing_fps=11988, timing_row_exp_drv=0x09, timing_row_exp_fps=11988,
            timing_row_exp_ptr=0x11E3EC1D8,
        ),
    },
    "3k1620_120p_t440": {
        "title": "[EXP-E16] 3K 真16:9 2880x1620 @ 119.88p (drv=0x09, crop=5952x3348 比例严格一致, 时序 hmax=440/vmax=1820/ws62, 1-col)",
        "menu":  "MOV · FHD 119.88p (0x0177) 10-bit HEVC 4:2:0 150M (NTSC; E-Stab OFF; --no-lv)",
        "build": lambda lv: _build_fhd_hfr_og(
            DRV_3K_OG_11B, 2880, 1620, TIMING_ROW_3K120_VA, SCR_TIM_HFR120_VA, TIMING_3K120_H440_U32, lv,
            crop_wh=(5952, 3348), lv_asp=(16, 9), route_xpan=False,
            timing_fps=11988, timing_row_exp_drv=0x09, timing_row_exp_fps=11988,
            timing_row_exp_ptr=0x11E3EC1D8,
        ),
    },
    "3k1620_100p_min": {
        "title": "[EXP-E14] 3K 真16:9 2880x1620 @ 100.00p (已验证100p基底最小增量: 只改 h 1920->1620 + crop 3968->3348 + asp 3:2->16:9, 时序不动)",
        "menu":  "MOV · FHD 100.00p (0x00FB) 10-bit HEVC 4:2:0 150M (PAL; E-Stab OFF; --no-lv)",
        "build": lambda lv: _build_fhd_hfr_og(
            DRV_3K_OG_11B, 2880, 1620, TIMING_ROW_3K100_VA, SCR_TIM_3K100_VA, TIMING_3K100_SYNTH_U32, lv,
            crop_wh=(5952, 3348), lv_asp=(16, 9), route_xpan=False,
        ),
    },
    "ctl_1080_120p": {
        "title": "[EXP-C1] FHD 1920x1080 @ 119.88p control (drv=0x09 STOCK geom, 1-col, L5.2 200M) — 验证补丁通路本身是否有毒",
        "menu":  "MOV · FHD 119.88p (0x0177) 10-bit HEVC 4:2:0 150M (NTSC; E-Stab OFF; --no-lv)",
        "build": lambda lv: _build_fhd_hfr_og(
            DRV_3K_OG_11B, 1920, 1080, None, None, None, lv,
            crop_wh=(5952, 3348), lv_asp=(16, 9), route_xpan=False,
            desc_level=52, desc_bitrate=(200_000_000, 0), tile_2col=None,
        ),
    },
    "3k169_1728_2t": {
        "title": "[EXP-E12] 3K 5:3 2880x1728 @ 119.88p (drv=0x09 STOCK timing, 2-col 1440+1440 L5.2 200M, 596 MP/s height probe)",
        "menu":  "MOV · FHD 119.88p (0x0177) 10-bit HEVC 4:2:0 150M (NTSC; E-Stab OFF; --no-lv)",
        "build": lambda lv: _build_fhd_hfr_og(
            DRV_3K_OG_11B, 2880, 1728, None, None, None, lv,
            crop_wh=(5952, 3572), lv_asp=(5, 3), route_xpan=False,
            desc_level=52, desc_bitrate=(192_000_000, 200_000), tile_2col=(1440, 1440),
        ),
    },
    "3k169_120p_h374": {
        "title": "[EXP-E6] 3K 16:9 2880x1600 @ 119.88p (drv=0x09 374x2142/ws60 control vs E2, 1-col L5.2, 552 MP/s)",
        "menu":  "MOV · FHD 119.88p (0x0177) 10-bit HEVC 4:2:0 150M (NTSC; E-Stab OFF; --no-lv)",
        "build": lambda lv: _build_fhd_hfr_og(
            DRV_3K_OG_11B, 2880, 1600, TIMING_ROW_3K120_VA, SCR_TIM_HFR120_VA, TIMING_3K120_H374_U32, lv,
            crop_wh=(5952, 3312), lv_asp=(124, 69), route_xpan=False,
            timing_fps=11988, timing_row_exp_drv=0x09, timing_row_exp_fps=11988, timing_row_exp_ptr=0x11E3EC1D8,
            desc_level=52,
        ),
    },
    "cs6k_100p_stock18": {
        "title": "[EXP-E7] 6K Wide 5952x1280 @ 100.00p (drv=0x18 STOCK PAL 100p 600x1600, 2-col 2976+2976 L6.0, 762 MP/s)",
        "menu":  "MOV · FHD 100.00p (0x00FB) 10-bit HEVC 4:2:0 150M (PAL; E-Stab OFF; --no-lv; 2.37:1->1.96x desqueeze)",
        "build": lambda lv: _build_fhd_hfr_og(
            DRV_6K_1X3_12B, 5952, 1280, None, None, None, lv,
            crop_wh=(5952, 2512), lv_asp=(64, 27), route_xpan=True,
            desc_level=60, desc_bitrate=(192_000_000, 200_000), tile_2col=(2976, 2976),
        ),
    },
    "cs6k_w4608_100p": {
        "title": "[EXP-E7b] 6K-wide 4608x1280 @ 100.00p (drv=0x18 stock PAL 100p 600x1600, 2-col 2304+2304 L6.0, 589.8 MP/s) - E7 throughput control",
        "menu":  "MOV · FHD 100.00p (0x00FB) 10-bit HEVC 4:2:0 150M (PAL; E-Stab OFF; --no-lv; 3.60:1 desqueeze)",
        "build": lambda lv: _build_fhd_hfr_og(
            DRV_6K_1X3_12B, 4608, 1280, None, None, None, lv,
            crop_wh=(5760, 1600), lv_asp=(18, 5), route_xpan=True,
            desc_level=60, desc_bitrate=(192_000_000, 200_000), tile_2col=(2304, 2304),
        ),
    },
    "cs6k_120p_04": {
        "title": "[EXP-E8] 6K Wide 5952x1280 @ 119.88p (drv=0x04 1x3 520x1540/ws200, 2-col 2976+2976 L6.0, 913 MP/s)",
        "menu":  "MOV · FHD 119.88p (0x0177) 10-bit HEVC 4:2:0 150M (NTSC; E-Stab OFF; --no-lv; 2.37:1->1.96x desqueeze)",
        "build": lambda lv: _build_fhd_hfr_og(
            DRV_6K_1X3_11B, 5952, 1280, TIMING_ROW_EXP1_VA, SCR_TIM_HFR120_VA, TIMING_6K120_DRV04_U32, lv,
            crop_wh=(5952, 2512), lv_asp=(64, 27), route_xpan=True,
            timing_fps=11988, timing_row_exp_drv=0x02, timing_row_exp_fps=4795, timing_row_exp_ptr=0x11E3EB8A0,
            desc_level=60, desc_bitrate=(192_000_000, 200_000), tile_2col=(2976, 2976),
        ),
    },
    "cs46k_120p_2t": {
        "title": "[EXP-E9] 4.6K CinemaScope 4608x1920 @ 119.88p (drv=0x04 1x3 520x1540, square 2.40:1, 2-col L6.0, 1061 MP/s)",
        "menu":  "MOV · FHD 119.88p (0x0177) 10-bit HEVC 4:2:0 150M (NTSC; E-Stab OFF; --no-lv; native 2.40:1)",
        "build": lambda lv: _build_fhd_hfr_og(
            DRV_6K_1X3_11B, 4608, 1920, TIMING_ROW_EXP1_VA, SCR_TIM_HFR120_VA, TIMING_6K120_DRV04_U32, lv,
            crop_wh=(5952, 2480), lv_asp=(12, 5), route_xpan=True,
            timing_fps=11988, timing_row_exp_drv=0x02, timing_row_exp_fps=4795, timing_row_exp_ptr=0x11E3EB8A0,
            desc_level=60, desc_bitrate=(192_000_000, 200_000), tile_2col=(2304, 2304),
        ),
    },
    "cs6k_100p_0c": {
        "title": "[EXP-E10] 6K UltraScope 5952x1792 @ 100.00p (drv=0x0C 1x1 true no-binning 384x2500, 2-col L6.0, 1067 MP/s)",
        "menu":  "MOV · FHD 100.00p (0x00FB) 10-bit HEVC 4:2:0 150M (PAL; E-Stab OFF; --no-lv; native 1x1 3.32:1)",
        "build": lambda lv: _build_fhd_hfr_og(
            DRV_6K_SCOPE_11B, 5952, 1792, TIMING_ROW_EXP1_VA, SCR_TIM_HFR120_VA, TIMING_6K100_DRV0C_U32, lv,
            crop_wh=(5952, 1792), lv_asp=(93, 28), route_xpan=True,
            timing_fps=10000, timing_row_exp_drv=0x02, timing_row_exp_fps=4795, timing_row_exp_ptr=0x11E3EB8A0,
            desc_level=60, desc_bitrate=(192_000_000, 200_000), tile_2col=(2976, 2976),
        ),
    },
}


def _load_bins():
    import fw_locate as _fwl
    p06_path = str(_fwl.require_partition("p06"))
    p09_path = str(_fwl.require_partition("p09"))
    with open(p06_path, "rb") as f: p06 = f.read()
    with open(p09_path, "rb") as f: p09 = f.read()
    return p06_path, p06, p09_path, p09


def _read_stock_qword(p06, p09, qva: int) -> Optional[int]:
    if P06_BASE <= qva <= P06_BASE + len(p06) - 8:
        return struct.unpack_from("<Q", p06, qva - P06_BASE)[0]
    if P09_BASE <= qva <= P09_BASE + len(p09) - 8:
        return struct.unpack_from("<Q", p09, qva - P09_BASE)[0]
    if SCR_CTU_BASE <= qva < SCR_CTU_BASE + 0x1000:
        return 0  # scratch RAM zero baseline
    raise ValueError(f"VA 0x{qva:x} outside known P06/P09/SCR ranges")


def _compile_qwords(ops, p06, p09) -> List[Tuple[int, int, int, bool]]:
    """Merge (kind, va, new_val, expected_stock) into sorted list of (qva, stock_q, patch_q, is_scratch)."""
    # Deduplicate by (kind, va), last write wins
    dedup = {}
    for kind, va, val, exp in ops:
        dedup[(kind, va)] = (kind, va, val, exp)

    by_qva: Dict[int, List] = {}
    for kind, va, val, exp in dedup.values():
        qva = va & ~7
        boff = va & 7
        is_scr = (SCR_CTU_BASE <= qva < SCR_CTU_BASE + 0x1000)
        if qva not in by_qva:
            stk = _read_stock_qword(p06, p09, qva)
            by_qva[qva] = [stk, bytearray(struct.pack("<Q", stk)), is_scr]
        stk_q, pat_b, _ = by_qva[qva]
        stk_b = struct.pack("<Q", stk_q)
        if kind == "u32":
            assert boff in (0, 4), f"u32 unaligned @0x{va:x}"
            if exp is not None:
                got = struct.unpack_from("<I", stk_b, boff)[0]
                assert got == exp, f"Stock mismatch @0x{va:x}: bin=0x{got:08x}, exp=0x{exp:08x}"
            struct.pack_into("<I", pat_b, boff, val & 0xFFFFFFFF)
        elif kind == "u16":
            assert boff % 2 == 0, f"u16 unaligned @0x{va:x}"
            if exp is not None:
                got = struct.unpack_from("<H", stk_b, boff)[0]
                assert got == exp, f"Stock mismatch @0x{va:x}: bin=0x{got:04x}, exp=0x{exp:04x}"
            struct.pack_into("<H", pat_b, boff, val & 0xFFFF)
        else:
            raise ValueError(kind)

    # Return scratch qwords FIRST (so pointers written afterwards always point to initialized CTU arrays!)
    items = [(qva, stk, struct.unpack("<Q", pat_b)[0], is_scr) for qva, (stk, pat_b, is_scr) in sorted(by_qva.items())]
    scr_items = [x for x in items if x[3]]
    fw_items = [x for x in items if not x[3]]
    return scr_items + fw_items


def cmd_selftest(args):
    p06_path, p06, p09_path, p09 = _load_bins()
    for name, info in MODES.items():
        ops = info["build"](True)
        qwords = _compile_qwords(ops, p06, p09)
        n_scr = sum(1 for x in qwords if x[3])
        n_fw = len(qwords) - n_scr
        print(f"  [OK] {name:10s}: {len(ops):3d} ops -> {len(qwords):3d} aligned qwords ({n_scr:2d} scratch + {n_fw:3d} P06/P09)  | {info['title']}")
    print(f"SELFTEST PASS! (All {len(MODES)}/{len(MODES)} modes verified against {os.path.basename(p06_path)} & {os.path.basename(p09_path)})")
    return 0


def cmd_list(args):
    for name, info in MODES.items():
        print(f"  {name:10s} : {info['title']}")
        print(f"             Menu slot: {info['menu']}")
    return 0


def _check_camera(c, port):
    mp._cmd(c, "", 0.4)
    ver = mp._cmd(c, "version", 0.8)
    if "DC-S9" not in ver or "0210" not in ver:
        raise RuntimeError(f"Camera identity check failed on {port}: {ver!r}")


def _open_console_wait(port: str, wait_s: int = 30):
    """等 USB-CDC 重新枚举后再连（docs/05 §一：掉线后 1-2 秒重枚举，这里放宽到 wait_s 秒）。"""
    import time as _t
    end = _t.time() + wait_s
    last = None
    while True:
        try:
            return mp._open_console(port)
        except Exception as e:
            last = e
            print("  [WAIT] %s 尚未就绪(%s), 等待重新枚举…" % (port, type(e).__name__))
        if _t.time() >= end:
            raise OSError("等待 %ds 后仍无法打开 %s: %s" % (wait_s, port, last))
        _t.sleep(1.0)


def cmd_install(args):
    _, p06, _, p09 = _load_bins()
    info = MODES[args.mode]
    ops = info["build"](not args.no_lv)
    qwords = _compile_qwords(ops, p06, p09)
    if args.dry_run:
        print(f"[DRY-RUN] {args.mode} ({info['title']}): {len(qwords)} qwords ready.")
        for qva, stk, pat, is_scr in qwords:
            tag = "SCR" if is_scr else ("P09" if qva >= P09_BASE else "P06")
            print(f"  [{tag}] 0x{qva:x}: 0x{stk:016x} -> 0x{pat:016x}")
        return 0

    c, port = _open_console_wait(args.port)
    try:
        _check_camera(c, port)
        # Strict preflight on non-scratch FW qwords
        live_map = {}
        n_fw = sum(1 for x in qwords if not x[3])
        print(f"[{port}] Preflight verifying {n_fw} FW qwords for '{args.mode}'...")
        for idx, (qva, stk, pat, is_scr) in enumerate(qwords, 1):
            if is_scr:
                continue
            for attempt in range(6):
                try:
                    cur = struct.unpack("<Q", mp._dq_bytes(c, qva, 8))[0]
                    break
                except OSError as e:
                    print(f"  [WARN] preflight link drop @0x{qva:x} ({e}); reconnect {attempt + 1}/6")
                    time.sleep(1.2)
                    c = mp._open_console(args.port)[0]
                    _check_camera(c, args.port)
            if cur not in (stk, pat):
                raise RuntimeError(f"Preflight mismatch @0x{qva:x}: live=0x{cur:016x}, stock=0x{stk:016x}. Restore other mode first!")
            live_map[qva] = cur
        written = 0
        skipped = 0
        total = len(qwords)
        def _reopen(cur_c):
            try:
                cur_c.close()
            except Exception:
                pass
            time.sleep(1.2)
            enc, ep = mp._open_console(args.port)
            _check_camera(enc, ep)
            return enc

        for i, (qva, stk, pat, is_scr) in enumerate(qwords, 1):
            if (not is_scr) and live_map.get(qva) == pat:
                skipped += 1
                continue
            last = None
            for attempt in range(6):
                try:
                    mp._eq_bytes(c, qva, struct.pack("<Q", pat))
                    rb = struct.unpack("<Q", mp._dq_bytes(c, qva, 8))[0]
                    if rb != pat:
                        raise RuntimeError(f"Readback mismatch @0x{qva:x}: 0x{rb:016x} != 0x{pat:016x}")
                    last = None
                    break
                except OSError as e:
                    last = e
                    print(f"  [WARN] link drop @0x{qva:x} ({e}); reconnect & retry {attempt + 1}/6")
                    try:
                        c = _reopen(c)
                    except Exception as e2:
                        print(f"  [WARN] reopen failed: {e2}")
                        time.sleep(1.5)
            if last is not None:
                raise RuntimeError(f"write failed @0x{qva:x} after retries: {last}")
            written += 1
            if written % 20 == 0 or i == total:
                print(f"  progress: {i}/{total} qwords ({written} written, {skipped} already set)")
        print(f"[{port}] mlmode_s9 '{args.mode}' INSTALLED & VERIFIED ({written} written, {skipped} skipped, lv={not args.no_lv}, 100% RAM-only)!")
        print(f"  Select in camera menu: {info['menu']}")
        print("  IMPORTANT: Switch away & back to that mode once so sensor/ISP re-reads LUT & crop!")
    finally:
        c.close()
    return 0


def cmd_status(args):
    _, p06, _, p09 = _load_bins()
    ops = MODES[args.mode]["build"](not args.no_lv)
    qwords = _compile_qwords(ops, p06, p09)
    c, port = _open_console_wait(args.port)
    try:
        _check_camera(c, port)
        n_pat = n_stk = n_oth = 0
        for qva, stk, pat, is_scr in qwords:
            cur = struct.unpack("<Q", mp._dq_bytes(c, qva, 8))[0]
            if cur == pat: n_pat += 1
            elif cur == stk: n_stk += 1
            else: n_oth += 1
        print(f"[{port}] '{args.mode}': PATCHED={n_pat} STOCK={n_stk} OTHER={n_oth} (total {len(qwords)} qwords)")
    finally:
        c.close()
    return 0


def cmd_restore(args):
    _, p06, _, p09 = _load_bins()
    ops = MODES[args.mode]["build"](True)
    qwords = _compile_qwords(ops, p06, p09)
    # Restore FW pointers FIRST (reversed order), then zero scratch
    c, port = _open_console_wait(args.port)
    try:
        _check_camera(c, port)
        restored = 0
        for qva, stk, pat, is_scr in reversed(qwords):
            if is_scr:
                continue
            cur = struct.unpack("<Q", mp._dq_bytes(c, qva, 8))[0]
            if cur != stk:
                mp._eq_bytes(c, qva, struct.pack("<Q", stk))
                rb = struct.unpack("<Q", mp._dq_bytes(c, qva, 8))[0]
                if rb != stk:
                    raise RuntimeError(f"Restore mismatch @0x{qva:x}")
                restored += 1
        print(f"[{port}] mlmode_s9 '{args.mode}' RESTORED TO STOCK ({restored} qwords restored).")
    finally:
        c.close()
    return 0


def main():
    ap = argparse.ArgumentParser(description="DC-S9 FW0210 Full-Sensor Modes Engine (3K OG + CinemaScope + True LV)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("selftest"); p.set_defaults(fn=cmd_selftest)
    p = sub.add_parser("list"); p.set_defaults(fn=cmd_list)
    for cname, fn in [("install", cmd_install), ("status", cmd_status), ("restore", cmd_restore)]:
        p = sub.add_parser(cname)
        p.add_argument("mode", choices=sorted(MODES))
        p.add_argument("--port", default=None)
        p.add_argument("--no-lv", action="store_true", help="Skip True Live View aspect hooks (isolate recording)")
        if cname == "install":
            p.add_argument("--dry-run", action="store_true", help="Print all qword patches offline without touching COM")
        p.set_defaults(fn=fn)
    args = ap.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())

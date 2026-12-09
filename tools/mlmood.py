#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""mlmood.py — lumix-s9-mod 统一总控（2026-12-07/08 真机实测 PASS 的 13 档 + 待实拍 1 档 S13_2kog_60p）

适用机型：Panasonic LUMIX DC-S9 (MC8259 FW 0210)
安全底线：100% RAM-only，零 Flash / eMMC / EEPROM 写入；关机扣电池 5 秒即 100% 回归原厂。

已真机实测 PASS 的 5 大方向 / 13 档功能：
  Track A · 原生菜单解锁 (`S0b_native_menu`)
    - 机内原生出现 42 档 ProRes 422 / 422 HQ + 43 档 200–800M All-Intra + Bank-7 4K 内存解锁
  Track B · 真 0% NR & 0% 锐化 (`S1_nr0_full`)
    - 28 条 4 字节指令 / 11 个 ISP 阶段（修复 ALPHASEL=1，受控 A/B 实测噪声中位 1.276x、p90 1.680x、锐化 -9~-19%）
  Track C · 全画幅宽银幕 CinemaScope / XPan (`S2_cs6k_25p`, `S3_cs4k_25p`, `S4_cs4k_240`, `S5_cs4k_83`)
    - 6K CS 5952x2512@25p / 4K CS 4096x1728@25p & 50p / 4K XPan 4096x1536 (8:3) @50p
  Track D · 全画幅 3K Open Gate 48/50/60p (`S6_3kog_2880`, `S7_3kog_2976`)
    - 2880x1920@50p & 2976x1984@50p（精确 6K/2，2x2 binning 12-bit，锁机位 FOV k=1.010 全幅实证）
  Track E · 全画幅高帧率 100/120p Open Gate & Scope (`S8_2kog_120p`, `S9_3k_cs_120p`, `S10_3k_us_120p`, `S11_24k_og_100p`, `S12_3kog_100p`)
    - 补全 PAL 全幅槽位 slot 50 (0x32, 原厂 drv=0x18) + calc_crop_wh 硬编码 6000x3368 (0x11CBEA68C/654)
    - + 自研 drv=0x09 2x2 全高 100p 精准时序 (hmax=448/vmax=2142/ws5=60)，突破 S5 II BROKEN 限制直冲 2880x1920@100p (553 MP/s)！

注意：
  - S2..S12 默认附加 `--no-lv`（跳过 Live View 钩子 0x11cc5fa70），因为真机实测热写该地址会触发 USB-CDC 掉线重枚举。
  - 若需强制测试 LV 钩子，请显式传入 `--with-lv`。
  - Track E 高帧率模式务必在机内关闭「电子防抖（E-防抖）」，避免走另一处硬编码 16:9 裁切分支。

用法：
  python -X utf8 tools/mlmood.py preflight
  python -X utf8 tools/mlmood.py list
  python -X utf8 tools/mlmood.py install <stage_id> [--port COM3] [--with-lv] [--dry-run]
  python -X utf8 tools/mlmood.py status  <stage_id> [--port COM3]
  python -X utf8 tools/mlmood.py restore <stage_id> [--port COM3]
  python -X utf8 tools/mlmood.py restore-all [--port COM3]
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = sys.executable

PREFLIGHT_CMDS = [
    ("ProRes 422/HQ 底层校验 (mlprores)",     [PY, str(HERE / "mlprores.py"), "selftest"]),
    ("原生菜单 ProRes+All-I (mlunlock_s9)",  [PY, str(HERE / "mlunlock_s9.py"), "selftest"]),
    ("真 0% NR & 0% 锐化 v2 (mlnr0_v2)",     [PY, str(HERE / "mlnr0_v2.py"), "selftest"]),
    ("全幅 CS / XPan / 3K OG (mlmode_s9)",   [PY, str(HERE / "mlmode_s9.py"), "selftest"]),
]

VERIFIED_STAGES = {
    "S0b_native_menu": {
        "track": "Track A · 原生菜单解锁",
        "desc": "机内原生 ProRes 422/HQ (42 档) + All-Intra 200-800M (43 档) + 4K Bank-7",
        "evidence": "P1057845/P1057846: ProRes 4096x2160 25p yuv422p10le 818.0 Mbps",
        "menu": "武装后切换一次系统频率或录制格式刷新菜单；「录制文件格式」出现 ProRes，MOV 列表底部出现 200-800M All-I",
        "install": [PY, str(HERE / "mlunlock_s9.py"), "install", "--feature", "menu"],
        "status":  [PY, str(HERE / "mlunlock_s9.py"), "status"],
        "restore": [PY, str(HERE / "mlunlock_s9.py"), "restore", "--feature", "menu"],
        "is_mode": False,
    },
    "S1_nr0_full": {
        "track": "Track B · 0% NR & 0% 锐化",
        "desc": "全链路 0% 降噪 + 0% 锐化 (28 条指令 / 11 ISP 阶段，含 ALPHASEL=1 + pq_3dnr + SPNR0/1)",
        "evidence": "P1057853(B1) vs P1057854(T1): 噪声中位 1.276x, p90 1.680x, 锐度 0.914x, Lap p99 0.812x",
        "menu": "武装后务必切换一次 Photo Style（如 Standard->V-Log->Standard）触发 ISP setup+tuning 重载",
        "install": [PY, str(HERE / "mlnr0_v2.py"), "install", "--profile", "full"],
        "status":  [PY, str(HERE / "mlnr0_v2.py"), "status"],
        "restore": [PY, str(HERE / "mlnr0_v2.py"), "restore", "--profile", "full"],
        "is_mode": False,
    },
    "S2_cs6k_25p": {
        "track": "Track C · CinemaScope 6K",
        "desc": "6K CinemaScope 5952x2512 @ 24/25/30p (2.37:1 全幅)",
        "evidence": "P1057855: HEVC 5952x2512 @25p yuv420p10le 198.9 Mbps (2.3699:1)",
        "menu": "MOV · 6K (5952x3968) 25p/24p/29.97p 10-bit HEVC 4:2:0，切走再切回一次",
        "install": [PY, str(HERE / "mlmode_s9.py"), "install", "cs6k_25p"],
        "status":  [PY, str(HERE / "mlmode_s9.py"), "status", "cs6k_25p"],
        "restore": [PY, str(HERE / "mlmode_s9.py"), "restore", "cs6k_25p"],
        "is_mode": True,
    },
    "S3_cs4k_25p": {
        "track": "Track C · CinemaScope 4K",
        "desc": "4K/C4K CinemaScope 3840x1600 / 4096x1728 @ 24/25/30p (解开历史停录卡死)",
        "evidence": "P1057856: HEVC 4096x1728 @25p yuv420p10le 151.8 Mbps (2.3704:1)，起停回放正常",
        "menu": "MOV · 4K/C4K 25p/24p/29.97p 10-bit HEVC 4:2:0（勿选 H.264 4:2:2），切走再切回一次",
        "install": [PY, str(HERE / "mlmode_s9.py"), "install", "cs4k_25p"],
        "status":  [PY, str(HERE / "mlmode_s9.py"), "status", "cs4k_25p"],
        "restore": [PY, str(HERE / "mlmode_s9.py"), "restore", "cs4k_25p"],
        "is_mode": True,
    },
    "S4_cs4k_240": {
        "track": "Track C · CinemaScope 4K HFR",
        "desc": "4K/C4K CinemaScope 3840x1600 / 4096x1728 @ 48/50/60p (全宽 11-bit drv=0x0C)",
        "evidence": "P1057857: HEVC 4096x1728 @50p yuv420p10le 196.9 Mbps (288帧/5.76s, 354 MP/s)",
        "menu": "MOV · 4K/C4K 50p/48p/59.94p 10-bit HEVC 4:2:0，切走再切回一次",
        "install": [PY, str(HERE / "mlmode_s9.py"), "install", "cs4k_240"],
        "status":  [PY, str(HERE / "mlmode_s9.py"), "status", "cs4k_240"],
        "restore": [PY, str(HERE / "mlmode_s9.py"), "restore", "cs4k_240"],
        "is_mode": True,
    },
    "S5_cs4k_83": {
        "track": "Track C · XPan 8:3",
        "desc": "4K/C4K XPan 满宽 8:3 (3840x1440 / 4096x1536 @ 48/50/60p，100% 满宽 5952)",
        "evidence": "P1057858: HEVC 4096x1536 @50p yuv420p10le 196.4 Mbps (2.6667 = 8:3)",
        "menu": "MOV · 4K/C4K 50p/48p/59.94p 10-bit HEVC 4:2:0，切走再切回一次",
        "install": [PY, str(HERE / "mlmode_s9.py"), "install", "cs4k_83"],
        "status":  [PY, str(HERE / "mlmode_s9.py"), "status", "cs4k_83"],
        "restore": [PY, str(HERE / "mlmode_s9.py"), "restore", "cs4k_83"],
        "is_mode": True,
    },
    "S6_3kog_2880": {
        "track": "Track D · 3K Open Gate",
        "desc": "3K Open Gate 2880x1920 @ 48/50/60p (全幅 2x2 Binning 12-bit drv=0x08 黄金安全档)",
        "evidence": "P1057860: HEVC 2880x1920 @50p yuv420p10le 196.3 Mbps (3:2 Open Gate)",
        "menu": "MOV · 4K (3840x2160) 50p/59.94p/48p 10-bit HEVC 4:2:0，切走再切回一次",
        "install": [PY, str(HERE / "mlmode_s9.py"), "install", "3kog_2880"],
        "status":  [PY, str(HERE / "mlmode_s9.py"), "status", "3kog_2880"],
        "restore": [PY, str(HERE / "mlmode_s9.py"), "restore", "3kog_2880"],
        "is_mode": True,
    },
    "S7_3kog_2976": {
        "track": "Track D · 3K Open Gate (核心)",
        "desc": "3K Open Gate 2976x1984 @ 48/50/60p (精确 6K/2，全幅 2x2 Binning 12-bit)",
        "evidence": "P1057866 vs P1057865(原厂6K): 2976x1984@50p 197.1M, FOV k=1.010, 分=0.981, 偏移(-0.2%,-0.2%)",
        "menu": "MOV · 4K (3840x2160) 50p/59.94p/48p 10-bit HEVC 4:2:0，切走再切回一次",
        "install": [PY, str(HERE / "mlmode_s9.py"), "install", "3kog_2976"],
        "status":  [PY, str(HERE / "mlmode_s9.py"), "status", "3kog_2976"],
        "restore": [PY, str(HERE / "mlmode_s9.py"), "restore", "3kog_2976"],
        "is_mode": True,
    },
    "S8_2kog_120p": {
        "track": "Track E · HFR 100/120p Open Gate",
        "desc": "2K Open Gate 1920x1280 @ 100/120p (全幅 3:2, drv=0x06 3x3 11-bit, 246 MP/s)",
        "evidence": "P1057884: HEVC 1920x1280 @100p yuv420p10le 71.1M (6.72s/672f), CLAHE-SIFT k=1.0000 (正圆)",
        "menu": "关闭 E-防抖；MOV · FHD 100.00p (0x00FB) / 119.88p (0x0177) 10-bit HEVC 4:2:0 150M，切走再切回一次",
        "install": [PY, str(HERE / "mlmode_s9.py"), "install", "2kog_120p"],
        "status":  [PY, str(HERE / "mlmode_s9.py"), "status", "2kog_120p"],
        "restore": [PY, str(HERE / "mlmode_s9.py"), "restore", "2kog_120p"],
        "is_mode": True,
    },
    "S9_3k_cs_120p": {
        "track": "Track E · HFR 100/120p CinemaScope",
        "desc": "3K CinemaScope 2880x1152 @ 100/120p (2.50:1 全宽, drv=0x17 2x2 原生 HFR, 332 MP/s)",
        "evidence": "P1057885: HEVC 2880x1152 @100p yuv420p10le 121.0M (4.80s/480f, 0/99重帧), k=1.0048 (正圆)",
        "menu": "关闭 E-防抖；MOV · FHD 100.00p (0x00FB) / 119.88p (0x0177) 10-bit HEVC 4:2:0 150M，切走再切回一次",
        "install": [PY, str(HERE / "mlmode_s9.py"), "install", "3k_cs_120p"],
        "status":  [PY, str(HERE / "mlmode_s9.py"), "status", "3k_cs_120p"],
        "restore": [PY, str(HERE / "mlmode_s9.py"), "restore", "3k_cs_120p"],
        "is_mode": True,
    },
    "S10_3k_us_120p": {
        "track": "Track E · HFR 100/120p UltraScope",
        "desc": "3K UltraScope 2880x960 @ 100/120p (3.00:1 极宽, drv=0x17 2x2 原生 HFR, 276 MP/s)",
        "evidence": "P1057886: HEVC 2880x960 @100p yuv420p10le 112.5M (5.76s/576f, 0/99重帧), 180内点 sx=1.0059 vs CS (正圆)",
        "menu": "关闭 E-防抖；MOV · FHD 100.00p (0x00FB) / 119.88p (0x0177) 10-bit HEVC 4:2:0 150M，切走再切回一次",
        "install": [PY, str(HERE / "mlmode_s9.py"), "install", "3k_us_120p"],
        "status":  [PY, str(HERE / "mlmode_s9.py"), "status", "3k_us_120p"],
        "restore": [PY, str(HERE / "mlmode_s9.py"), "restore", "3k_us_120p"],
        "is_mode": True,
    },
    "S11_24k_og_100p": {
        "track": "Track E · HFR 100p 2.4K Open Gate",
        "desc": "2.4K Open Gate 2400x1600 @ 100.00p (全幅 3:2, drv=0x09 2x2 11-bit + 448x2142/ws60, 384 MP/s)",
        "evidence": "P1057892 vs P1057891(6K): HEVC 2400x1600 @100p 115.2M (11.04s/1104f, 0/99重帧), SIFT k=0.9996 (正圆)",
        "menu": "关闭 E-防抖；MOV · FHD 100.00p (0x00FB) 10-bit HEVC 4:2:0 150M (PAL)，切走再切回一次",
        "install": [PY, str(HERE / "mlmode_s9.py"), "install", "24k_og_100p"],
        "status":  [PY, str(HERE / "mlmode_s9.py"), "status", "24k_og_100p"],
        "restore": [PY, str(HERE / "mlmode_s9.py"), "restore", "24k_og_100p"],
        "is_mode": True,
    },
    "S12_3kog_100p": {
        "track": "Track E · HFR 100p 3K Open Gate (旗舰)",
        "desc": "3K Open Gate 2880x1920 @ 100.00p (全幅 3:2, drv=0x09 2x2 11-bit + 448x2142/ws60, 553 MP/s)",
        "evidence": "P1057894 vs P1057891(6K): HEVC 2880x1920 @100p 44.9M (10.56s/1056f, 0/99重帧), SIFT k=1.0015 (正圆)",
        "menu": "关闭 E-防抖；MOV · FHD 100.00p (0x00FB) 10-bit HEVC 4:2:0 150M (PAL)，切走再切回一次",
        "install": [PY, str(HERE / "mlmode_s9.py"), "install", "3kog_100p"],
        "status":  [PY, str(HERE / "mlmode_s9.py"), "status", "3kog_100p"],
        "restore": [PY, str(HERE / "mlmode_s9.py"), "restore", "3kog_100p"],
        "is_mode": True,
    },
    "S13_2kog_60p": {
        "track": "Track D · 2K Open Gate 48/50/60p",
        "desc": "2K Open Gate 1920x1280 @ 48/50/60p (全幅 3:2, UHD 路径 2x2 12-bit drv=0x08, 122.9 MP/s @50p)",
        "evidence": "待实拍认证：离线编译 110 qword (8 SCR + 102 固件)；几何与时序同源 S6/S7 已验证 UHD 路径",
        "menu": "关闭 E-防抖；MOV · 4K (3840x2160) 50p/59.94p/48p 10-bit HEVC 4:2:0，切走再切回一次",
        "install": [PY, str(HERE / "mlmode_s9.py"), "install", "2kog_60p"],
        "status":  [PY, str(HERE / "mlmode_s9.py"), "status", "2kog_60p"],
        "restore": [PY, str(HERE / "mlmode_s9.py"), "restore", "2kog_60p"],
        "is_mode": True,
    },
    "X422_4K_OG_50p": {
        "track": "Track X4 · H.264 10-bit 4:2:2（编码器标准几何）",
        "desc": "4K Open Gate 变形宽银幕 4:2:2：编码器保持原厂 UHD50 3840x2160，传感器 5952x3968(3:2) 裁切压入 16:9，回放纵向压扁",
        "evidence": "P1057915: H.264 High 4:2:2 3840x2160 yuv422p10le 50.000p 199.5 Mbps 480帧/9.6s；-aspect 3:2 remux 后 SAR 27:32 / DAR 3:2",
        "menu": "MOV · 4K (3840x2160) 50p · H.264 10-bit 4:2:2 · 200M，切走再切回一次",
        "install": [PY, str(HERE / "mlmode_s9_422_exp.py"), "install", "x422_4k_og_50p", "--force"],
        "status":  [PY, str(HERE / "mlmode_s9_422_exp.py"), "status", "x422_4k_og_50p"],
        "restore": [PY, str(HERE / "mlmode_s9_422_exp.py"), "restore", "x422_4k_og_50p"],
        "is_mode": True,
    },
    "X422_4K_5994p": {
        "track": "Track X4 · H.264 10-bit 4:2:2（编码器标准几何）",
        "desc": "4K Open Gate 3840x2160 @59.94p H.264 High 4:2:2 200M：3:2 全幅 5952x3968 压入 16:9（取景边界与 6K OG 一致，回放需 -aspect 3:2 remux）；像素率 497.2 MP/s = 原厂编码器已验证上限 1.00x",
        "evidence": "P1057925.MOV: H.264 High 4:2:2 3840x2160 yuv422p10le 59.940p(60000/1001) 190.5 Mbps 540帧/9.0s；status OTHER 0（编码器全盘接受），起停正常",
        "menu": "MOV · 4K (3840x2160) 59.94p · H.264 10-bit 4:2:2 · 200M [NTSC]，切走再切回一次",
        "install": [PY, str(HERE / "mlmode_s9_422_exp.py"), "install", "x422_4k_5994p", "--force"],
        "status":  [PY, str(HERE / "mlmode_s9_422_exp.py"), "status", "x422_4k_5994p"],
        "restore": [PY, str(HERE / "mlmode_s9_422_exp.py"), "restore", "x422_4k_5994p"],
        "is_mode": True,
    },
}


def _run(cmd: list[str], quiet: bool = False) -> int:
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    if not quiet or res.returncode != 0:
        if res.stdout:
            print(res.stdout.rstrip())
        if res.stderr:
            print(res.stderr.rstrip(), file=sys.stderr)
    return res.returncode


def cmd_preflight(args) -> int:
    print("=== lumix-s9-mod Offline Preflight Regression (FW 0210) ===")
    ok = bad = 0
    for name, cmd in PREFLIGHT_CMDS:
        rc = _run(cmd, quiet=not args.verbose)
        tag = "PASS" if rc == 0 else "FAIL"
        print(f"  [{tag}] {name}")
        if rc == 0:
            ok += 1
        else:
            bad += 1
    print(f"\nPREFLIGHT SUMMARY: {ok}/{len(PREFLIGHT_CMDS)} PASS, {bad} FAIL")
    return 0 if bad == 0 else 1


def cmd_list(args) -> int:
    print("=== lumix-s9-mod 能力清单 (%d 档 / 6 大方向：%d 真机 PASS + 1 待实拍) ===" % (len(VERIFIED_STAGES), len(VERIFIED_STAGES)-1))
    print("    色度采样: S2-S13 只能选 10-bit HEVC 4:2:0 (选 4:2:2 -> 取景冻死/停录) | S0b 只有 4:2:2 (ProRes 422/HQ, All-Intra) | S1 与采样无关")
    print("    机内画质对照: 3K/2K OG 60p -> MOV 4K(3840x2160) 50p | 100/120p OG/3K -> MOV FHD 100.00p/119.88p 150M (100p 要 PAL) | 6K CS -> MOV 6K 25p | 4K CS/XPan -> MOV 4K/C4K 25p 或 50p")
    print("    完整对照表: README 的「拍什么档 -> 机内画质选哪条」")
    for sid, info in VERIFIED_STAGES.items():
        print(f"\n  [{sid}] ({info['track']})")
        print(f"      说明: {info['desc']}")
        print(f"      实证: {info['evidence']}")
        print(f"      菜单: {info['menu']}")
        _chroma = ("H.264 10-bit 4:2:2（编码器标准几何）" if sid.lower().startswith("x422")
                   else ("只能 10-bit HEVC 4:2:0" if sid.startswith(("S2_", "S3_", "S4_", "S5_", "S6_", "S7_", "S8_", "S9_", "S10_", "S11_", "S12_", "S13_"))
                   else ("仅 4:2:2（ProRes 422/HQ、All-Intra）" if sid.startswith("S0b") else "与采样无关（仅改 ISP）")))
        print(f"      采样: {_chroma}")

    # ---- 探索版 4:2:2（未实测，不在 VERIFIED_STAGES 内，不能被当成已验证档位） ----
    try:
        import mlmode_s9_422_exp as x422
        _v422 = [k for k in VERIFIED_STAGES if k.lower().startswith("x422")]
        print("\n=== [探索版 · 未实测] H.264 4:2:2 编码路径 (%d 档未测，另有 %d 档已 PASS) ==="
              % (len(x422.EXPERIMENTAL_MODES) - len(_v422), len(_v422)))
        print("    定位: 只改 H.264 4:2:2 DESC 几何，HEVC DESC/TILE 全段剥离；验收看 pix_fmt=yuv422p10le")
        print("    计划: docs/09「Round 1B · PAL 制式 — 4:2:2 编码路径试验」（10 步，1B.1 冒烟门）")
        print("    离线门: python -X utf8 tools/audit_422.py（当前 AUDIT PASS 10 档 / 1 警告）")
        print("    覆盖: U1 整槽全量改 DESC（51 条兄弟，命中率 100%）；U2 缓冲门限 w*h*2.5 <= subA 池上界")
        for mid in sorted(x422.EXPERIMENTAL_MODES):
            if mid in _v422:
                continue
            print(f"\n  [{mid}]")
            print(f"      说明: {x422.EXPERIMENTAL_MODES[mid]['title']}")
            print(f"      菜单: {x422.EXPERIMENTAL_MODES[mid]['menu']}")
            print(f"      安装: python -X utf8 tools/mlmode_s9_422_exp.py install {mid} --no-lv --port COM3")
            try:
                _ops = x422.EXPERIMENTAL_MODES[mid]["build"](False)
                _addrs = sorted({d for kd, va, _v, _e in _ops if isinstance(va, int)
                                 and kd == "u32"
                                 for d in x422.STOCK_422_DESC
                                 if d + 0x04 <= va < d + 0x60})
                _runs = sorted({x422._run_of(d) for d in _addrs})
                _cap = min(x422._buf_capacity(d) for d in _addrs) if _addrs else 0
                _frame = 0
                for d in _addrs:
                    _w = next((op[2] for op in _ops if op[1] == d + 0x04), 0)
                    _h = next((op[2] for op in _ops if op[1] == d + 0x08), 0)
                    _frame = max(_frame, int(_w * _h * x422.BYTES_PER_PX_422_10B))
                print("      DESC: %d 条 / %d 槽（%s） 缓冲 %.1fx"
                      % (len(_addrs), len(_runs),
                         " ".join("%s %d/%d" % (r, sum(1 for d in _addrs if x422._run_of(d) == r),
                                                len(x422.T422.SIBLING_422_RUN[r][2])) for r in _runs),
                         (float(_cap) / _frame) if _frame else 0.0))
            except Exception as e:
                print("      [!] 覆盖率计算失败: %s" % e)
    except Exception as e:
        print(f"\n[!] 4:2:2 探索档清单省略: {e}")
    # ---- 探索版 低帧率兼容探针（未实测，不进 VERIFIED_STAGES） ----
    try:
        import mlmode_s9_lowfps_exp as lf
        print("\n=== [探索版 · 未实测] 低帧率兼容性探针 (%d 档) ===" % len(lf.MODES))
        print("    定位: 母档已验证的高帧几何, 只换菜单/帧率家族降到 25p/29.97p; 原生 drv=0x08 不合成时序")
        print("    计划: docs/09「Round 1C · PAL 低帧率兼容探针」+ Round 2 步骤 2.4")
        print("    离线门: python -X utf8 tools/mlmode_s9_lowfps_exp.py selftest")
        print("    证据: cs4k_240(50p)+cs4k_25p(25p) 已双双 PASS, 本组把结论外推到 3K OG/2K OG")
        for mid in sorted(lf.MODES):
            print(f"\n  [{mid}]")
            print(f"      说明: {lf.MODES[mid]['title']}")
            print(f"      菜单: {lf.MODES[mid]['menu']}")
            print(f"      安装: python -X utf8 tools/mls9txt.py build --lowfps  -> S9_{mid.upper()}.TXT")
    except Exception as e:
        print(f"\n[!] 低帧率探索档清单省略: {e}")
    return 0


def _append_common(cmd: list[str], info: dict, args, for_install: bool = False) -> list[str]:
    out = list(cmd)
    if getattr(args, "port", None):
        out.extend(["--port", args.port])
    if info["is_mode"] and not getattr(args, "with_lv", False):
        out.append("--no-lv")
    if for_install and getattr(args, "dry_run", False):
        if info["is_mode"] or "mlunlock_s9.py" in out[1]:
            out.append("--dry-run")
    return out


def cmd_install(args) -> int:
    info = VERIFIED_STAGES[args.stage_id]
    cmd = _append_common(info["install"], info, args, for_install=True)
    print(f"=== Installing {args.stage_id}: {info['desc']} ===")
    if info["is_mode"] and not args.with_lv:
        print("  [SAFE] 默认启用 --no-lv（跳过热写会掉线的 LV 钩子 0x11cc5fa70）")
    print(f"  菜单指引: {info['menu']}")
    return _run(cmd)


def cmd_status(args) -> int:
    info = VERIFIED_STAGES[args.stage_id]
    cmd = _append_common(info["status"], info, args)
    return _run(cmd)


def cmd_restore(args) -> int:
    info = VERIFIED_STAGES[args.stage_id]
    cmd = _append_common(info["restore"], info, args)
    print(f"=== Restoring {args.stage_id} -> STOCK ===")
    return _run(cmd)


def cmd_restore_all(args) -> int:
    print("=== Restoring ALL verified lumix-s9-mod stages to STOCK ===")
    rc_any = 0
    for sid, info in VERIFIED_STAGES.items():
        cmd = _append_common(info["restore"], info, args)
        print(f"\n--- {sid} ---")
        rc = _run(cmd)
        if rc != 0:
            rc_any = rc
    return rc_any


def main() -> int:
    ap = argparse.ArgumentParser(description="lumix-s9-mod — DC-S9 FW0210 Verified Mod Suite")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("preflight", help="离线校验全部通过模块（逐字节核对 P05/P06/P09）")
    p.add_argument("-v", "--verbose", action="store_true")
    p.set_defaults(fn=cmd_preflight)

    p = sub.add_parser("list", help="列出全部真机实测 PASS 档位与实证摘要")
    p.set_defaults(fn=cmd_list)

    for action, fn in (("install", cmd_install), ("status", cmd_status), ("restore", cmd_restore)):
        p = sub.add_parser(action)
        p.add_argument("stage_id", choices=sorted(VERIFIED_STAGES.keys()))
        p.add_argument("--port", default=None)
        p.add_argument("--with-lv", action="store_true", help="显式启用 LV 钩子（默认禁用以避免热写掉线）")
        if action == "install":
            p.add_argument("--dry-run", action="store_true")
        p.set_defaults(fn=fn)

    p = sub.add_parser("restore-all", help="依次尝试复原全部 14 档至原厂态")
    p.add_argument("--port", default=None)
    p.add_argument("--with-lv", action="store_true")
    p.set_defaults(fn=cmd_restore_all)

    args = ap.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())

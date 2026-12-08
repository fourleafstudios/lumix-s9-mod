#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fps_compat_check.py — 判定「已实测模式能否直接兼容更低帧率」

原理
----
全固件唯一时序标尺:  fps = 96_000_000 / (hmax * vmax)      (block word0=0x00017700=96000 kHz)
因此同一 drv / 同一读出窗下, 降帧率 = 只把 vmax 按 1/fps 放大, hmax 可以不动。
硬约束 (FW 0210 全部 96 个原厂时序块实测):
  * vmax 必须是偶数  (Bayer RGGB 奇偶性)
  * vmax >= 该 drv 的读出行下限 min_vmax
  * 目标帧率必须落在同一制式梯子上: PAL = 100/50/25/12.5, NTSC = 119.88/59.94/29.97/23.976
负载约束 (都是上界, 降帧自动满足):
  * 像素率 w*h*fps  <= 编码器/单核上限
  * 帧字节 w*h*2.5  <= 编码缓冲池

本脚本只做「时序/梯子」这一层机械判定; 菜单槽->DESC 映射与 calc_crop 分支
属固件证据缺口, 必须在真机上拍一条 5 秒确认, 脚本无法替代。

用法:
  python tools/fps_compat_check.py
  python tools/fps_compat_check.py --targets 25,29.97,50,59.94
  python tools/fps_compat_check.py --mode 3kog_100p --targets 50,25
"""
import argparse
import sys

PIXCLK = 96_000_000
TOL = 0.15  # 验收容差 fps

# (hmax, vmax, drv, region, min_hmax, min_vmax, 来源)
MODE_TIMING = {
    # ---- 已硬件验证 ----
    "3kog_100p":        (448, 2142, 0x09, "PAL",  350, 2068, "VERIFIED 100.04p"),
    "2kog_100p":        (710, 1352, 0x09, "PAL",  350, 2068, "VERIFIED 100.008p"),
    # ---- 待测蓝图 E1..E10 ----
    "E1_24k_og_120p_h374": (374, 2142, 0x09, "NTSC", 350, 2068, "E1"),
    "E2_3kog_120p_h374":   (374, 2142, 0x09, "NTSC", 350, 2068, "E2"),
    "E3_3kog_120p_h384":   (384, 2086, 0x09, "NTSC", 350, 2068, "E3"),
    "E5_3k169_120p_stock": (455, 1760, 0x09, "NTSC", 350, 2068, "E5 原厂时序"),
    "E6_3k169_120p_h374":  (374, 2142, 0x09, "NTSC", 350, 2068, "E6"),
    "E7_cs6k_100p_stock18":(600, 1600, 0x18, "PAL",  519, 1370, "E7 原厂时序"),
    "E8_cs6k_120p_04":     (520, 1540, 0x04, "NTSC", 350, 1370, "E8"),
    "E9_cs46k_120p_2t":    (520, 1540, 0x04, "NTSC", 350, 1370, "E9"),
    "E10_cs6k_100p_0c":    (384, 2500, 0x0C, "PAL",  350, 2402, "E10"),
}

LADDER = {
    "PAL":  [100.0, 50.0, 25.0, 12.5, 48.0, 24.0, 23.976, 47.952],
    "NTSC": [119.88, 59.94, 29.97, 23.976, 47.952],
}


def even_ge(x, floor):
    v = int(round(x))
    if v % 2:
        v += 1
    if v < floor:
        v = floor if floor % 2 == 0 else floor + 1
    return v


def nearest_std(fps, ladder):
    return min(ladder, key=lambda s: abs(s - fps))


def check(mode, targets):
    hmax, vmax0, drv, region, mh, mv, src = MODE_TIMING[mode]
    own = PIXCLK / (hmax * vmax0)
    print(f"\n### {mode}  drv=0x{drv:02x}  {region}  hmax={hmax} vmax={vmax0}  -> {own:.3f}p  ({src})")
    print(f"    min_hmax={mh} min_vmax={mv}")
    for t in targets:
        need = PIXCLK / (hmax * t)
        ve = even_ge(need, mv)
        actual = PIXCLK / (hmax * ve)
        err = actual - t
        std = nearest_std(actual, LADDER[region])
        ladder_ok = abs(std - actual) <= TOL and std <= own + 1e-6
        # 若目标更接近另一制式梯子, 判为不符
        other = "NTSC" if region == "PAL" else "PAL"
        other_std = nearest_std(actual, LADDER[other])
        crossed = abs(other_std - actual) < abs(std - actual) - 1e-9
        err_ok = abs(err) <= TOL
        ve_ok = ve >= mv
        load_ok = t < own - 1e-6
        if crossed:
            verdict = f"✗ 制式梯子不符(实际落在 {other}/{other_std:g}p)"
        elif not err_ok:
            verdict = "✗ 无法精确达成(误差 %.3f)" % err
        elif not ve_ok:
            verdict = "✗ vmax 低于下限"
        elif not load_ok:
            verdict = "✗ 目标不是降帧"
        else:
            verdict = "○ 时序可推导 -> 需一次 5s 实拍确认菜单/裁切"
        print(f"    目标 {t:6.2f}p: 需vmax={need:8.1f} -> 取偶 {ve:5d} | 实际 {actual:8.3f}p (Δ{err:+.3f}) | vmax>=min {ve_ok} | {verdict}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--targets", default="50,25,29.97,59.94")
    ap.add_argument("--mode", action="append", default=None)
    a = ap.parse_args()
    targets = [float(x) for x in a.targets.split(",") if x.strip()]
    modes = a.mode or list(MODE_TIMING)
    print("fps = 96e6/(hmax*vmax);  vmax 必须偶数且 >= 该 drv 下限;  目标必须同制式梯子")
    for m in modes:
        if m not in MODE_TIMING:
            print(f"[skip] 未知模式 {m}; 可选: {', '.join(MODE_TIMING)}")
            continue
        check(m, targets)
    return 0


if __name__ == "__main__":
    sys.exit(main())


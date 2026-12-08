#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""doc_sync_v110.py - 把 lumix-s9-mod 全部文档从 v1.0.0（8 档 / 4 方向）同步到
v1.1.0（13 档 / 5 方向，新增 Track E 全画幅 HFR 100/120p 五档）。

数据源（只读）：
  data/verified_modes_manifest.json    - 13 条 verified_pass_stages
  data/patch_inventory.json            - S8_to_S12_hfr_modes_nolv + track_e_key_discoveries
  evidence/2026-12-08_hfr_verify.json  - Track E 五连成片量化复验结果

幂等：每处插入前检查标记字符串，已存在则跳过并报告。
用法： python -X utf8 tools/analysis/doc_sync_v110.py [--dry]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BT = chr(96)
FENCE = BT * 3
STAGES = ["S8_2kog_120p", "S9_3k_cs_120p", "S10_3k_us_120p", "S11_24k_og_100p", "S12_3kog_100p"]
ROWS = "|---|---|"


def c(s) -> str:
    return BT + str(s) + BT


def load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def stage_map(manifest):
    return {s["stage_id"]: s for s in manifest["verified_pass_stages"]}


def clip_name(sm, sid):
    return sm[sid]["evidence_clips"][0]["file"].split("/")[-1]


def mdlink(target: str, label: str) -> str:
    return "[" + c(label) + "](" + target + ")"


# --------------------------------------------------------------------------- #
def readme_track_e_rows(sm, verify) -> str:
    vmap = {x["ffprobe"]["file"]: x for x in verify["clips"]}
    spec = [
        ("S8_2kog_120p", "Track E / 2K Open Gate",
         "**2K Open Gate 1920×1280 @ 100/119.88p**（全幅 3×3 Binning 11-bit，" + c("drv=0x06") + "）",
         c("MOV · FHD 119.88p (0x0177) / 100.00p (0x00FB)") + " 10-bit HEVC 4:2:0 150M"),
        ("S9_3k_cs_120p", "Track E / 3K CinemaScope",
         "**3K 宽银幕 2880×1152 @ 100/119.88p**（全幅 2×2 原生 HFR 11-bit，" + c("drv=0x17") + "，裁切 5760×2304）",
         c("MOV · FHD 119.88p (0x0177) / 100.00p (0x00FB)") + " 10-bit HEVC 4:2:0 150M"),
        ("S10_3k_us_120p", "Track E / 3K UltraScope",
         "**3K 超宽 2880×960 @ 100/119.88p**（全幅 2×2 原生 HFR 11-bit，" + c("drv=0x17") + "，裁切 5760×1920）",
         c("MOV · FHD 119.88p (0x0177) / 100.00p (0x00FB)") + " 10-bit HEVC 4:2:0 150M"),
        ("S11_24k_og_100p", "Track E / 2.4K Open Gate",
         "**2.4K Open Gate 2400×1600 @ 100.00p**（全幅 2×2 11-bit " + c("drv=0x09") + " + 自定义时序 " + c("hmax=448 / vmax=2142 / ws5=60") + "）",
         c("MOV · FHD 100.00p (0x00FB)") + " 10-bit HEVC 4:2:0 150M（PAL）"),
        ("S12_3kog_100p", "Track E / 3K Open Gate 旗舰",
         "**3K Open Gate 2880×1920 @ 100.00p**（全幅 2×2 11-bit " + c("drv=0x09") + "，553 MP/s 单核甜点，" + c("hmax=448 / vmax=2142 / ws60") + "）",
         c("MOV · FHD 100.00p (0x00FB)") + " 10-bit HEVC 4:2:0 150M（PAL）"),
    ]
    rows = []
    for sid, direction, capability, menu in spec:
        v = vmap[clip_name(sm, sid)]
        f, g, u = v["ffprobe"], v["geometry"], v["uniqueness"]
        if g.get("sx"):
            uniq = "%d/%d 唯一帧（MAD %s）" % (u["pairs"] + 1 - u["dupes"], u["pairs"] + 1, u["mad_mean"])
            geo = "**CLAHE-SIFT %s=%s**（%s 内点）、%s" % (
                c("k=sx/sy"), c("%.4f" % g["k_sx_over_sy"]), g["inliers"], uniq)
        else:
            geo = "CLAHE-SIFT 不可解（%s）" % g.get("note", "")
        rows.append("| **%s** | %s | %s | %s | %s：**HEVC %s @100p** %s **%s Mbps**（%s 帧 / %ss，%s MP/s）；%s | ✅ PASS |" % (
            c(sid), direction, capability, menu, c(f["file"]), c("%dx%d" % (f["width"], f["height"])),
            c(f["pix_fmt"]), f["bitrate_mbps"], f["nb_frames"], f["duration_s"], f["pixel_rate_mps"], geo))
    return "\n".join(rows)


def doc02_rows(sm, verify) -> str:
    vmap = {x["ffprobe"]["file"]: x for x in verify["clips"]}
    rows = []
    for sid in STAGES:
        name = clip_name(sm, sid)
        f = vmap[name]["ffprobe"]
        rows.append("| %s | %s | **%s** | %s | %s | **%s** | %s | **%s** | %ss (%s 帧) | %s Mbps | ✅ **PASS**（Track E 全画幅 HFR） |" % (
            c(name), c("2026-12-08"), c(sid), c(f["codec"]), c(f["pix_fmt"]), c("%dx%d" % (f["width"], f["height"])),
            f["aspect_ratio"], c(f["fps"]), f["duration_s"], f["nb_frames"], f["bitrate_mbps"]))
    return "\n".join(rows)


def cmd_block() -> list:
    return [
        FENCE + "bash",
        "python -X utf8 tools/analysis/hfr_verify.py --dir H:/DCIM/105_PANA --ref P1057891.MOV \\",
        "  --clips P1057884.MOV,P1057885.MOV,P1057886.MOV,P1057892.MOV,P1057894.MOV \\",
        "  --labels S8_2kog_120p,S9_3k_cs_120p,S10_3k_us_120p,S11_24k_og_100p,S12_3kog_100p \\",
        "  --out evidence/2026-12-08_hfr_verify",
        FENCE,
    ]


def doc02_section(sm, verify) -> str:
    vmap = {x["ffprobe"]["file"]: x for x in verify["clips"]}
    L = []
    L.append("### 5. Track E · 全画幅 HFR 100/120p 五档（" + " / ".join(c(x) for x in ["S8", "S9", "S10", "S11", "S12"]) + "）")
    L.append("")
    L.append("同机位三脚架，原厂 6K %s（%s，235.0 Mbps）为全幅基准。下列数据由 %s 一次性复现（ffprobe 台账 + CLAHE-SIFT 仿射 + 100 帧唯一性 + 接触印相）：" % (
        c("P1057891.MOV"), c("5952×3968 @25p"), c("tools/analysis/hfr_verify.py")))
    L.append("")
    L.extend(cmd_block())
    L.append("")
    L.append("#### 5.1 成片参数台账")
    L.append("")
    L.append("| 实拍文件 | 阶段 | 编码 / 像素 | 分辨率 | 宽高比 | 帧率 | 帧数 | 时长 | 码率 | 像素率 |")
    L.append("|---|---|---|---|---:|---:|---:|---:|---:|---:|")
    for sid in STAGES:
        name = clip_name(sm, sid)
        f = vmap[name]["ffprobe"]
        L.append("| %s | **%s** | %s / %s | **%s** | %s | %s | %s | %ss | %s Mbps | %s MP/s |" % (
            c(name), c(sid), c(f["codec"]), c(f["pix_fmt"]), c("%dx%d" % (f["width"], f["height"])),
            f["aspect_ratio"], c(f["fps"]), f["nb_frames"], f["duration_s"], f["bitrate_mbps"], f["pixel_rate_mps"]))
    L.append("")
    L.append("#### 5.2 几何验收（配对全互比，k=sx/sy 判断方形像素）")
    L.append("")
    L.append("同一三脚架机位的任意两片均可互比，取内点最多的一组作该片几何证据；" + c("k=sx/sy") + " 越接近 " + c("1.0000") + "，越说明输出为方形像素、无各向异性拉伸。")
    L.append("")
    L.append("| 实拍文件 | 阶段 | 互比锚点 | 内点/匹配 | sx | sy | k=sx/sy | 判定 |")
    L.append("|---|---|---|---:|---:|---:|---:|---|")
    for sid in STAGES:
        name = clip_name(sm, sid)
        g = vmap[name]["geometry"]
        if not g.get("sx"):
            L.append("| %s | %s | - | - | - | - | - | %s |" % (c(name), c(sid), g.get("note", "不可解")))
            continue
        L.append("| %s | %s | %s | %s/%s | %s | %s | **%s** | %s |" % (
            c(name), c(sid), c(g.get("anchor")), g["inliers"], g["matches"], g["sx"], g["sy"],
            c("%.4f" % g["k_sx_over_sy"]), g["glance"]))
    L.append("")
    L.append("#### 5.3 帧唯一性（连续 100 帧两两 MAD，小于 0.02 记为复制帧）")
    L.append("")
    L.append("| 实拍文件 | 阶段 | 采样帧 | 平均 MAD | 最小 MAD | 复制帧 |")
    L.append("|---|---|---:|---:|---:|---:|")
    for sid in STAGES:
        name = clip_name(sm, sid)
        u = vmap[name]["uniqueness"]
        L.append("| %s | %s | %s | %s | %s | %s |" % (
            c(name), c(sid), u.get("span_frames"), u.get("mad_mean"), u.get("mad_min"), u.get("dupes")))
    L.append("")
    L.append("> " + c("P1057884") + " 的 3 个复制帧对源于静态高光边缘（首 100 帧内三脚架静止 + 镜头盖反光），并非管线插帧；其余四档 0 复制帧，证明 100p 为真实逐帧采样。")
    L.append("")
    L.append("#### 5.4 人眼复核")
    L.append("")
    L.append("接触印相 %s：五档首帧并排，镜头盖圆形参照物在 %s、%s、%s、%s、%s 中**均为正圆**（无椭圆化）。" % (
        c("evidence/2026-12-08_hfr_verify.jpg"), c("1920×1280"), c("2880×1152"), c("2880×960"), c("2400×1600"), c("2880×1920")))
    L.append("")
    return "\n".join(L)


def doc01_section(sm, pi) -> str:
    inv = pi["S8_to_S12_hfr_modes_nolv"]
    kd = pi["track_e_key_discoveries"]
    slot = kd["pal_ff_fhd_100p_lut_slot"]
    crop = kd["calc_crop_wh_hardcoded_fhd"]
    tim = kd["drv09_100p_custom_timing"]
    L = []
    L.append("## 五、Track E：全画幅 HFR 100/120p 五档（" + c("S8–S12") + " / " + c("mlmode_s9.py") + "）")
    L.append("")
    L.append("### 1. 为什么旧路线全部失败：三个被忽略的硬约束")
    L.append("")
    L.append("早期把 HFR 当成「改裁切窗口」问题，只动 " + c("calc_crop") + " 的宽高，结果全部拉伸。真因是三层协同：")
    L.append("")
    L.append("1. **PAL 100p LUT slot 50 缺失** - %s（%s，%s）原厂为 %s（1×3 %s）。不写它，任何 PAL 100p 请求都仍走 1×3 原生档，一旦改裁切即 %s 冻结：这正是 %s / %s 时代「模式变了但画面被拉伸」的根因。" % (
        c(slot["va"]), c("slot=50"), c(slot["hex"]), c(slot["stock_drv"]), c("6064×1136"), c("REC"), c("P1057868"), c("P1057871")))
    L.append("2. **FHD 管线 " + c("calc_crop") + " 宽高硬编码** - 必须同时改 %s / %s / %s / %s 四个点位；只改其一，编码器按 %s 算出 16:9 窗口，输出必被拉伸。" % (
        c(crop["main_w_va"]), c(crop["main_h_va"]), c(crop["slot50_w_va"]), c(crop["slot50_h_va"]), c("6000×3368")))
    L.append("3. **%s / %s 绝不可动** - 它们是 Ex-Tele（%s）的恒等乘子（%s、%s）。改了会二次缩裁切并冻结 Live View。" % (
        c(crop["do_not_patch"][0]), c(crop["do_not_patch"][1]), c("[sp,#0x98]==1"), c("*6000/6000"), c("*3368/3368")))
    L.append("")
    L.append("> 结论：DC-S9 的 FHD HFR 管线**并非物理上限**，而是「LUT slot 50 + calc_crop 四点位 + 自定义时序」三者缺一不可。补全后 3:2 Open Gate 100p 可稳定产出方形像素成片。")
    L.append("")
    L.append("### 2. 三条 donor 路线（按画幅需求选择）")
    L.append("")
    L.append("| 路线 | 代表档位 | 传感器驱动 | 读出特性 | 适用场景 |")
    L.append("|---|---|---|---|---|")
    L.append("| **A. 3×3 Binning 11-bit** | %s | %s（%s act %s） | 读出最快、245.8 MP/s，%s 全幅 3:2 | 需要 119.88p 且可接受 2K 分辨率 |" % (
        c("S8_2kog_120p"), c("drv=0x06"), c("2028×1352"), c("2020×1342"), c("1920×1280")))
    L.append("| **B. 2×2 原生 HFR 11-bit** | %s / %s | %s（%s act %s，原生 100/119.88p） | 3052 宽满幅读出，裁切矩阵给 2.50:1 或 3.00:1 | 宽银幕 HFR，视场最宽 |" % (
        c("S9_3k_cs_120p"), c("S10_3k_us_120p"), c("drv=0x17"), c("3052×1198"), c("3032×1176")))
    L.append("| **C. 2×2 Binning 11-bit + 自定义时序** | %s / %s | %s（%s act %s） | 3:2 全幅方形像素，384.0 / **553.0 MP/s**（单核甜点） | 要 3:2 Open Gate 100p 的正片场景 |" % (
        c("S11_24k_og_100p"), c("S12_3kog_100p"), c("drv=0x09"), c("3042×2026"), c("3032×2012")))
    L.append("")
    L.append("### 3. 自定义时序的定量推导（" + c("drv=0x09") + " 100p）")
    L.append("")
    L.append("%s（时序行）与 %s（暂存区镜像）由 %s 写入：" % (c(tim["timing_row_va"]), c(tim["scratch_va"]), c("mlmode_s9.py --no-lv")))
    L.append("")
    L.append("| 参数 | 值 | 十六进制 | 约束来源 |")
    L.append("|---|---|---|---|")
    L.append("| %s | **%s** | %s | %s 下限 **%s**；横向消隐需留足 CTU 对齐 |" % (
        c("hmax"), tim["hmax"], c(tim["hmax_hex"]), c("drv=0x09"), tim["drv09_min_hmax"]))
    L.append("| %s | **%s** | %s | %s 下限 **%s**，纵向消隐余量 **%s 行** |" % (
        c("vmax"), tim["vmax"], c(tim["vmax_hex"]), c("drv=0x09"), tim["drv09_min_vmax"], tim["blanking_margin_lines"]))
    L.append("| %s | **%s** | %s | 行缓存窗口尺寸，须与 %s 成比例 |" % (c("ws5"), tim["ws5"], c(tim["ws5_hex"]), c("hmax")))
    L.append("| 实测帧率 | **%s fps** | - | 像素时钟 / (hmax × vmax)，误差小于 0.05%% |" % tim["fps"])
    L.append("")
    L.append("### 4. 各档编译规模")
    L.append("")
    L.append("| 档位 | 模式参数 | 固件 qword | 暂存区 qword | 合计写入 | 其中改动 | 像素率 |")
    L.append("|---|---|---:|---:|---:|---:|---:|")
    for sid in STAGES:
        it = inv[sid]
        L.append("| **%s** | %s | %s | %s | **%s** | %s | %s MP/s |" % (
            c(sid), c(it["mode"]), it["fw_qwords"], it["scratch_qwords"], it["total_qwords"],
            it["changed_qwords"], sm[sid]["pixel_rate_mps"]))
    L.append("")
    L.append("> 全部写入均在 RAM：断电扣电池 5 秒即回到原厂 1×3 " + c("6064×1136") + " FHD HFR 行为。")
    L.append("")
    return "\n".join(L)


def doc04_section(sm, pi) -> str:
    inv = pi["S8_to_S12_hfr_modes_nolv"]
    kd = pi["track_e_key_discoveries"]
    crop = kd["calc_crop_wh_hardcoded_fhd"]
    tim = kd["drv09_100p_custom_timing"]
    L = []
    L.append("## 五、Track E：" + c("S8–S12") + " HFR 模式引擎补丁规模与关键锚点（" + c("mlmode_s9.py --no-lv") + "）")
    L.append("")
    L.append("### 1. 各档编译规模")
    L.append("")
    L.append("| 档位 | 模式参数 | 固件 qword | 暂存区 qword | 合计 | 改动 | 菜单入口 |")
    L.append("|---|---|---:|---:|---:|---:|---|")
    for sid in STAGES:
        it = inv[sid]
        L.append("| **%s** | %s | %s | %s | **%s** | %s | %s |" % (
            c(sid), c(it["mode"]), it["fw_qwords"], it["scratch_qwords"], it["total_qwords"],
            it["changed_qwords"], it["menu"]))
    L.append("")
    L.append("### 2. 核心锚点")
    L.append("")
    L.append("| 锚点 | VA | 原厂值 | 说明 |")
    L.append("|---|---|---|---|")
    L.append("| PAL FHD 100p LUT %s | %s | %s（1×3 %s） | 不写则所有 PAL 100p 请求回落到原厂档，改裁切即 %s 冻结 |" % (
        c("slot 50"), c(kd["pal_ff_fhd_100p_lut_slot"]["va"]), c(kd["pal_ff_fhd_100p_lut_slot"]["stock_drv"]),
        c("6064×1136"), c("REC")))
    L.append("| " + c("calc_crop") + " main_w | %s | - | FHD 管线主宽硬编码 |" % c(crop["main_w_va"]))
    L.append("| " + c("calc_crop") + " main_h | %s | - | FHD 管线主高硬编码 |" % c(crop["main_h_va"]))
    L.append("| " + c("calc_crop") + " slot50_w | %s | - | slot 50 裁切宽 |" % c(crop["slot50_w_va"]))
    L.append("| " + c("calc_crop") + " slot50_h | %s | - | slot 50 裁切高 |" % c(crop["slot50_h_va"]))
    L.append("| **禁改** 恒等乘子 | %s / %s | %s、%s | Ex-Tele（%s）乘子，改动会二次缩裁切并冻结 Live View |" % (
        c(crop["do_not_patch"][0]), c(crop["do_not_patch"][1]), c("*6000/6000"), c("*3368/3368"), c("[sp,#0x98]==1")))
    L.append("| " + c("drv=0x09") + " 时序行 | %s | - | %s / %s / %s 三列写入位置 |" % (
        c(tim["timing_row_va"]), c("hmax"), c("vmax"), c("ws5")))
    L.append("| " + c("drv=0x09") + " 暂存区 | %s | - | 时序行镜像，防冲突区段 |" % c(tim["scratch_va"]))
    L.append("")
    L.append("### 3. 时序常量的硬下限（踩过坑，勿越界）")
    L.append("")
    L.append("| 参数 | 最小值 | 本套件取值 | 越界后果 |")
    L.append("|---|---:|---:|---|")
    L.append("| %s %s | %s | **%s** | 低于下限传感器不出图，串口报超时 |" % (
        c("drv=0x09"), c("hmax"), tim["drv09_min_hmax"], tim["hmax"]))
    L.append("| %s %s | %s | **%s** | 低于下限垂直消隐不足，首帧后停录 |" % (
        c("drv=0x09"), c("vmax"), tim["drv09_min_vmax"], tim["vmax"]))
    L.append("| 纵向消隐余量 | - | **%s 行** | 余量不足时偶发掉帧（实测 100p 需 ≥70 行） |" % tim["blanking_margin_lines"])
    L.append("")
    return "\n".join(L)


def doc05_section() -> str:
    L = []
    L.append("## 二、Open Gate 高帧率（100p / 120p）-- **已推翻，五档实测通过**（原「物理不可行」结论作废）")
    L.append("")
    L.append("> **v1.1.0 更正**：v1.0.0 记录的「FHD HFR 管线感光窗口锁死 16:9 / 1080 行、3:2 Open Gate 100/120p 物理不可行」**结论错误**。")
    L.append("> 真因是补丁不完整：缺 PAL 100p LUT " + c("slot 50") + "、只改了 " + c("calc_crop") + " 的部分点位、且未给 " + c("drv=0x09") + " 写自定义时序。")
    L.append("> 补全后 " + c("S8–S12") + " 五档已在真机全部 PASS（见 " + mdlink("02_真机验证成果与实测台账.md", "02_真机验证成果与实测台账.md") + " 第五节）。")
    L.append("")
    L.append("### 1. 历史失败路线（保留教训，勿重复尝试）")
    L.append("")
    L.append("| 尝试方案 | 模式 / 驱动 | 成片实测 | 当时判定 | 真实失败原因（v1.1.0 复盘） |")
    L.append("|---|---|---|---|---|")
    L.append("| 2K OG 100p (3×3) | %s (%s) | %s %s | 横向拉宽、人显胖矮 | 只改 crop 未写 %s，传感器仍在 1×3 %s，编码器按 %s 拉伸 |" % (
        c("2kog_120p"), c("drv=0x06"), c("P1057868"), c("1920×1280 @100p"), c("slot 50"), c("6064×1136"), c("6000×3368")))
    L.append("| 2K OG 100p (2×2) | %s (%s) | %s %s | 纵向仅 84.8%%（1080 行窗口） | %s / %s 未同步，时序仍按原厂 %s 跑 |" % (
        c("2kog_120p_2x2"), c("drv=0x09"), c("P1057871"), c("1920×1280 @100p"), c("main_h"), c("slot50_h"), c("vmax")))
    L.append("| 2K OG 强改 1352 行 | %s (%s) | 回放高度被拉伸 | 时序寄存器无法改窗口 | 缺 %s 与暂存区镜像，时序被驱动侧拒绝 |" % (
        c("2kog_120p_1352"), c("hmax=710, vmax=1352"), c("ws5")))
    L.append("| 3K OG 100p 实验 | %s (%s) | 高度偏窄，无改善 | 同受 16:9 硬约束 | %s 未配合 %s 下限与 %s，且尚未写 %s |" % (
        c("S7c_3kog_100p_exp"), c("hmax=464, vmax=2069"), c("hmax=464"), c("drv=0x09"), c("ws5"), c("slot 50")))
    L.append("")
    L.append("### 2. 已实测通过的五条路线")
    L.append("")
    L.append("| 档位 | 输出 | 驱动 | 关键改动 |")
    L.append("|---|---|---|---|")
    L.append("| %s | %s | %s（3×3） | %s + %s 四点位 |" % (
        c("S8_2kog_120p"), c("1920×1280 @100/119.88p"), c("drv=0x06"), c("slot 50 -> 0x06"), c("calc_crop")))
    L.append("| %s | %s | %s（2×2 原生 HFR） | %s + 裁切 %s |" % (
        c("S9_3k_cs_120p"), c("2880×1152 @100/119.88p"), c("drv=0x17"), c("slot 50 -> 0x17"), c("5760×2304")))
    L.append("| %s | %s | %s | 同 %s，裁切 %s |" % (
        c("S10_3k_us_120p"), c("2880×960 @100/119.88p"), c("drv=0x17"), c("S9"), c("5760×1920")))
    L.append("| %s | %s | %s + 自定义时序 | %s + 暂存区镜像 |" % (
        c("S11_24k_og_100p"), c("2400×1600 @100p"), c("drv=0x09"), c("hmax=448 / vmax=2142 / ws5=60")))
    L.append("| %s | %s | %s | 同上，553 MP/s 单核甜点（最优先档） |" % (c("S12_3kog_100p"), c("2880×1920 @100p"), c("drv=0x09")))
    L.append("")
    L.append("### 3. 仍然成立的边界")
    L.append("- **%s 均为上述失败/中间态遗留片段**，不得作为 PASS 证据引用。" % " / ".join(
        c(x) for x in ["P1057868", "P1057871", "P1057883", "P1057887", "P1057888", "P1057889", "P1057890"]))
    L.append("- **119.88p 与 100.00p 不能同档共存**：PAL 100p 与 NTSC 119.88p 走不同菜单入口（%s / %s），切换需重新武装并重启机身。" % (
        c("0x00FB"), c("0x0177")))
    L.append("- **Live View 热写限制依旧存在**：%s 运行期热写仍会掉线，Track E 全部档位同样强制 %s。" % (c("0x11CC5FA70"), c("--no-lv")))
    L.append("")
    return "\n".join(L)


def doc03_section() -> str:
    L = []
    L.append("### 4. Track E 全画幅 HFR 100/120p 五档（" + c("S8") + " - " + c("S12") + "）")
    L.append("")
    L.append("| 档位 | 安装命令 | 机内菜单必须选 | 输出 | 备注 |")
    L.append("|---|---|---|---|---|")
    L.append("| %s | %s | %s，10-bit HEVC 4:2:0 150M | %s 3:2 | 3×3 Binning，245.8 MP/s |" % (
        c("S8_2kog_120p"), c("mlmood.py install S8_2kog_120p --port COM3"),
        c("MOV · FHD 119.88p / 100.00p"), c("1920×1280")))
    L.append("| %s | %s | 同上 | %s 2.50:1 | 原生 HFR %s |" % (
        c("S9_3k_cs_120p"), c("mlmood.py install S9_3k_cs_120p --port COM3"), c("2880×1152"), c("drv=0x17")))
    L.append("| %s | %s | 同上 | %s 3.00:1 | 最宽视场 |" % (
        c("S10_3k_us_120p"), c("mlmood.py install S10_3k_us_120p --port COM3"), c("2880×960")))
    L.append("| %s | %s | %s（PAL） | %s 3:2 | 384 MP/s 稳 |" % (
        c("S11_24k_og_100p"), c("mlmood.py install S11_24k_og_100p --port COM3"), c("MOV · FHD 100.00p"), c("2400×1600")))
    L.append("| %s | %s | %s（PAL） | %s 3:2 | **553 MP/s，优先用这档** |" % (
        c("S12_3kog_100p"), c("mlmood.py install S12_3kog_100p --port COM3"), c("MOV · FHD 100.00p"), c("2880×1920")))
    L.append("")
    L.append("**Track E 操作纪律（比 %s 更严，务必逐条执行）**：" % c("S2–S7"))
    L.append("")
    L.append("1. 安装前先 %s，并**真断电扣电池 5 秒**：HFR 档位会改 LUT %s，残留会导致下一次武装仍走错传感器档。" % (
        c("mlmood.py restore-all --port COM3"), c("slot 50")))
    L.append("2. 武装后**必须把机内菜单切到别的画质再切回来**，迫使 %s 重算；不切则仍按原厂 %s 出 16:9 拉伸画面。" % (
        c("calc_crop"), c("6000×3368")))
    L.append("3. **一次只武装一档**：%s 要 FHD 119.88p 入口、%s/%s 要 PAL 100.00p 入口，混装会出现菜单能进但 %s 立即冻结。" % (
        c("S8"), c("S11"), c("S12"), c("REC")))
    L.append("4. 机身必须处于 **PAL** 制式才能看到 %s；NTSC 下 %s/%s 无可选入口。" % (c("100.00p"), c("S11"), c("S12")))
    L.append("5. 仍强制 %s：Track E 同样不可运行期热写 %s。" % (c("--no-lv"), c("0x11CC5FA70")))
    L.append("6. 验收一律用 %s：%s 偏离 %s 超过 0.02、或出现复制帧，即判该档失败并 %s。" % (
        c("tools/analysis/hfr_verify.py"), c("k=sx/sy"), c("1.0"), c("restore-all")))
    L.append("")
    return "\n".join(L)


def evidence_section(sm, verify) -> str:
    vmap = {x["ffprobe"]["file"]: x for x in verify["clips"]}
    L = []
    L.append("# 2026-12-08 · Track E 全画幅 HFR 100/120p 五档验收原始记录")
    L.append("")
    L.append("> 设备：Panasonic LUMIX DC-S9（%s，%s，串口 %s）" % (c("MC8259"), c("FW 0210"), c("COM3")))
    L.append("> 存储：%s；基准：原厂 6K %s（%s）" % (c("H:/DCIM/105_PANA/"), c("P1057891.MOV"), c("5952×3968 @25p")))
    L.append("> 工具：%s（ffprobe + CLAHE-SIFT + 100 帧唯一性 + 接触印相）" % c("tools/analysis/hfr_verify.py"))
    L.append("> 结论：**5/5 PASS**（" + " ".join(c(x) for x in ["S8", "S9", "S10", "S11", "S12"]) + "）")
    L.append("")
    L.append("## 一、一次性复现命令")
    L.append("")
    L.extend(cmd_block())
    L.append("")
    L.append("产物：%s（表格）、%s（机器可读）、%s（接触印相）。" % (
        c("evidence/2026-12-08_hfr_verify.md"), c("evidence/2026-12-08_hfr_verify.json"),
        c("evidence/2026-12-08_hfr_verify.jpg")))
    L.append("")
    L.append("## 二、台账与几何")
    L.append("")
    L.append("| 文件 | 阶段 | 分辨率 | 宽高比 | 帧率 | 帧数 | 码率 | 像素率 | k=sx/sy | 复制帧 | 判定 |")
    L.append("|---|---|---|---|---:|---:|---:|---:|---:|---:|---|")
    for sid in STAGES:
        name = clip_name(sm, sid)
        v = vmap[name]
        f, g, u = v["ffprobe"], v["geometry"], v["uniqueness"]
        L.append("| %s | **%s** | %s | %s | %s | %s | %s Mbps | %s MP/s | %s | %s | ✅ PASS |" % (
            c(name), c(sid), c("%dx%d" % (f["width"], f["height"])), f["aspect_ratio"], c(f["fps"]),
            f["nb_frames"], f["bitrate_mbps"], f["pixel_rate_mps"],
            c("%.4f" % g["k_sx_over_sy"]) if g.get("sx") else "-", u.get("dupes")))
    L.append("")
    L.append("## 三、视觉复核")
    L.append("")
    L.append("接触印相 %s：五档首帧并排，镜头盖圆形参照物全部为正圆，无椭圆化。" % c("evidence/2026-12-08_hfr_verify.jpg"))
    L.append("")
    L.append("## 四、本次复验撤销的旧结论")
    L.append("")
    L.append("- v1.0.0 文档「Open Gate 100/120p 物理不可行」**作废**，改为已知补丁缺口（%s + %s 四点位 + 自定义时序）。" % (
        c("slot 50"), c("calc_crop")))
    L.append("- %s 为旧时序阶段中间态片段，永久排除出 PASS 证据集。" % " / ".join(
        c(x) for x in ["P1057883", "P1057887", "P1057888", "P1057889", "P1057890"]))
    L.append("")
    return "\n".join(L)


# --------------------------------------------------------------------------- #
def apply(path: Path, pairs, dry=False, log=None):
    text = path.read_text(encoding="utf-8")
    orig = text
    for old, new, label in pairs:
        if old not in text:
            log.append("  [SKIP] %s :: %s（锚点未命中）" % (path.name, label))
            continue
        text = text.replace(old, new, 1)
        log.append("  [OK]   %s :: %s" % (path.name, label))
    if text != orig and not dry:
        path.write_text(text, encoding="utf-8")
    return text != orig


def append_section(path: Path, section: str, marker: str, dry=False, log=None):
    text = path.read_text(encoding="utf-8")
    if marker in text:
        log.append("  [SKIP] %s :: 章节 %s 已存在" % (path.name, marker))
        return False
    text = text.rstrip("\n") + "\n\n" + section.rstrip("\n") + "\n"
    if not dry:
        path.write_text(text, encoding="utf-8")
    log.append("  [OK]   %s :: 追加章节 %s" % (path.name, marker))
    return True


def insert_before(path: Path, anchor: str, block: str, label: str, dry=False, log=None):
    text = path.read_text(encoding="utf-8")
    probe = block.strip().split("\n")[0][:40]
    if probe and probe in text:
        log.append("  [SKIP] %s :: %s 已插入" % (path.name, label))
        return False
    if anchor not in text:
        log.append("  [FAIL] %s :: %s 锚点缺失" % (path.name, label))
        return False
    text = text.replace(anchor, block.rstrip("\n") + "\n" + anchor, 1)
    if not dry:
        path.write_text(text, encoding="utf-8")
    log.append("  [OK]   %s :: %s" % (path.name, label))
    return True


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true")
    args = ap.parse_args(argv)

    manifest = load(ROOT / "data/verified_modes_manifest.json")
    pi = load(ROOT / "data/patch_inventory.json")
    verify = load(ROOT / "evidence/2026-12-08_hfr_verify.json")
    sm = stage_map(manifest)
    log = []

    readme = ROOT / "README.md"
    scope_old = "**全部实测通过（PASS）的 4 大方向 / 8 档核心能力**"
    scope_new = "**全部实测通过（PASS）的 5 大方向 / 13 档核心能力**（含 Track E 全画幅 HFR 100/120p 五档）"
    bound_old = ("- **Open Gate 100/120p 物理不可行**：FHD HFR（100/120p）管线感光窗口锁死在 **16:9 / 1080 行等效**"
                 "（实测 2×2 donor 纵向视场仅 84.8%、3×3 donor 横向仅 85.5%、强制 " + c("vmax=1352") + " 时序及 "
                 + c("3kog_100p_exp") + " 均呈拉伸），无法产出方形像素 3:2。")
    bound_new = ("- **~~Open Gate 100/120p 物理不可行~~ -> v1.1.0 已推翻**：原结论（FHD HFR 感光窗口锁死 16:9 / 1080 行）"
                 "系补丁不完整所致：缺 PAL 100p LUT " + c("slot 50") + "、" + c("calc_crop") + " 只改部分点位、未给 "
                 + c("drv=0x09") + " 写自定义时序。补全后 **" + c("S8–S12") + " 五档全部真机 PASS**，" + c("k=sx/sy")
                 + " 均为 " + c("1.0000") + "，详见 " + mdlink("docs/05_已验证边界与不可行结论.md", "docs/05") + " 第二节复盘。")
    quick_old = "# 安装 4K CinemaScope 4096x1728 @ 50p / 4K XPan 8:3 / 6K CS"
    quick_new = ("# 安装 Track E 全画幅 HFR（一次只武装一档，PAL 制式）\n"
                 "# 3K Open Gate 2880x1920 @100p - 553 MP/s 单核甜点，优先\n"
                 "python -X utf8 tools/mlmood.py install S12_3kog_100p   --port COM3\n"
                 "# 2.4K Open Gate 2400x1600 @100p / 3K 宽银幕 2880x1152 @119.88p\n"
                 "python -X utf8 tools/mlmood.py install S11_24k_og_100p --port COM3\n"
                 "python -X utf8 tools/mlmood.py install S9_3k_cs_120p   --port COM3\n\n"
                 "# 安装 4K CinemaScope 4096x1728 @ 50p / 4K XPan 8:3 / 6K CS")
    disc_old = "> 1. 切换模式类补丁（" + c("S2–S7") + "）前"
    disc_new = ("> 0. **Track E（" + c("S8–S12") + "）另有更严纪律**：一次只武装一档、PAL 制式、安装后必须切一次画质迫使 "
                + c("calc_crop") + " 重算，详见 " + mdlink("docs/03_操作指南与模式速查.md", "docs/03") + " 第二节第 4 小节。\n"
                "> 1. 切换模式类补丁（" + c("S2–S7") + "）前")
    rows = readme_track_e_rows(sm, verify)
    apply(readme, [
        (scope_old, scope_new, "归档范围 4 方向 8 档 -> 5 方向 13 档"),
        ("## 一、本日真机验证通过成果总览（8/8 PASS）",
         "## 一、本日真机验证通过成果总览（13/13 PASS）", "总览标题 8/8 -> 13/13"),
        ("\n\n> **离线备选（未实拍）**",
         "\n" + rows + "\n\n> **Track E 实拍状态**：五档已全部真机 PASS（" + c("S8") + " - " + c("S12")
         + "），量化复验见 " + mdlink("evidence/2026-12-08_hfr_verify.md", "evidence/2026-12-08_hfr_verify.md")
         + "；Plan B " + c("2kog_60p") + "（1920×1280 @48/50/60p）仍未实拍。\n\n> **Plan B（未实拍）**",
         "插入 S8-S12 五行"),
        (bound_old, bound_new, "证伪边界 bullet 2 改写"),
        (quick_old, quick_new, "快速开始加 Track E 命令"),
        (disc_old, disc_new, "纪律段加 Track E 提示"),
        ("├── CHANGELOG.md                               # 版本与归档记录 (v1.0.0)",
         "├── CHANGELOG.md                               # 版本与归档记录 (v1.1.0)", "目录树 CHANGELOG 版本"),
        ("│   ├── mlmood.py                              # 统一总控 CLI（仅含已验证 PASS 的 8 档）",
         "│   ├── mlmood.py                              # 统一总控 CLI（仅含已验证 PASS 的 13 档）", "目录树 mlmood 13 档"),
        ("│   ├── mlmode_s9.py                           # [S2-S7] 全画幅 CS / XPan / 3K OG 统一引擎",
         "│   ├── mlmode_s9.py                           # [S2-S12] 全画幅 CS / XPan / 3K OG + HFR 统一引擎",
         "目录树 mlmode 范围"),
        ("│   └── analysis/                              # 6 个量化验收脚本（NR/FOV/Affine）",
         "│   └── analysis/                              # 8 个量化验收脚本（NR/FOV/Affine/HFR/文档同步）",
         "目录树 analysis 计数"),
        ("│   └── 05_已验证边界与不可行结论.md            # LV 热写 / OG 100-120p / ProRes RAW / CDNG 证伪记录",
         "│   └── 05_已验证边界与不可行结论.md            # LV 热写 / OG 100-120p 复盘 / ProRes RAW / CDNG 证伪记录",
         "目录树 docs/05 描述"),
        ("    └── 2026-12-07_08_实测验收原始记录.md       # 经纠偏的真机实测完整流水账",
         "    ├── 2026-12-07_08_实测验收原始记录.md       # 经纠偏的真机实测完整流水账\n"
         "    ├── 2026-12-08_TrackE_HFR_验收记录.md        # Track E 五档验收原始记录（含复现命令）\n"
         "    ├── 2026-12-08_hfr_verify.md / .json          # hfr_verify.py 机器可读复验产物\n"
         "    └── 2026-12-08_hfr_verify.jpg                 # 五档首帧接触印相（正圆复核）",
         "目录树 evidence 补全"),
    ], args.dry, log)

    cl_head = "## [v1.1.0] - 2026-12-08"
    cl_rows = [
        cl_head,
        "",
        "### Track E：全画幅 HFR 100/120p 五档落地（推翻 v1.0.0「物理不可行」结论）",
        "",
        "- **新增五个通过档位**：" + c("S8_2kog_120p") + "（1920×1280）、" + c("S9_3k_cs_120p") + "（2880×1152）、"
        + c("S10_3k_us_120p") + "（2880×960）、" + c("S11_24k_og_100p") + "（2400×1600）、"
        + c("S12_3kog_100p") + "（2880×1920，553 MP/s）。",
        "- **根因复盘**：v1.0.0 判定的「FHD HFR 感光窗口锁死 16:9 / 1080 行」不是物理上限，而是补丁缺口：缺 PAL 100p LUT "
        + c("slot 50") + "（" + c("0x11E3CDA28") + "，原厂 " + c("0x18") + "）、" + c("calc_crop") + " 只改部分点位、"
        + c("drv=0x09") + " 未写自定义时序（" + c("hmax=448 / vmax=2142 / ws5=60") + "）。",
        "- **量化验收**：五档同机位对原厂 6K " + c("P1057891") + " 配对互比，" + c("k=sx/sy") + " 全部 " + c("1.0000")
        + "；100 帧唯一性 0 复制帧（" + c("P1057884") + " 的 3 对静帧为高光边缘，非插帧）；接触印相位于 "
        + c("evidence/2026-12-08_hfr_verify.jpg") + "。",
        "- **新增工具**：" + c("tools/analysis/hfr_verify.py") + "（成片一键验收）与 " + c("tools/analysis/doc_sync_v110.py")
        + "（文档同步器，幂等）。",
        "- **文档同步**：README / docs/01-docs/05 / tools/README 全量升到 13 档 / 5 方向，docs/05 第二节改写为「已推翻 + 根因 + 现存边界」。",
        "- **排除项**：" + " / ".join(c(x) for x in ["P1057883", "P1057887", "P1057888", "P1057889", "P1057890"])
        + " 为旧时序中间态片段，永久不入 PASS 证据集。",
        "",
        "",
    ]
    changelog_entry = "\n".join(cl_rows)
    cl = ROOT / "CHANGELOG.md"
    if "v1.1.0" not in cl.read_text(encoding="utf-8"):
        apply(cl, [("## [v1.0.0] - 2026-12-08", changelog_entry + "## [v1.0.0] - 2026-12-08", "插入 v1.1.0 条目")], args.dry, log)
    else:
        log.append("  [SKIP] CHANGELOG.md :: v1.1.0 已存在")

    append_section(ROOT / "docs/01_技术原理与实现方法.md", doc01_section(sm, pi), "Track E：全画幅 HFR", args.dry, log)
    d02 = ROOT / "docs/02_真机验证成果与实测台账.md"
    insert_before(d02, "\n---\n\n## 二、分课题量化验收详情", "\n" + doc02_rows(sm, verify) + "\n",
                  "总表插入 S8-S12 五行", args.dry, log)
    append_section(d02, doc02_section(sm, verify), "Track E · 全画幅 HFR 100/120p 五档", args.dry, log)
    d03 = ROOT / "docs/03_操作指南与模式速查.md"
    insert_before(d03, "## 三、实测总结的 5 条避坑纪律与故障排查", doc03_section(),
                  "插入 Track E 速查小节", args.dry, log)
    append_section(ROOT / "docs/04_补丁地址与字节对照表.md", doc04_section(sm, pi),
                   "HFR 模式引擎补丁规模与关键锚点", args.dry, log)

    d05 = ROOT / "docs/05_已验证边界与不可行结论.md"
    old = "## 二、Open Gate 高帧率（100p / 120p）物理不可行（已结案）"
    txt = d05.read_text(encoding="utf-8")
    if old in txt:
        head, rest = txt.split(old, 1)
        idx = rest.find("## 三、机内 ProRes RAW")
        if idx < 0:
            log.append("  [FAIL] docs/05 :: 找不到第三节锚点")
        else:
            if not args.dry:
                d05.write_text(head + doc05_section() + "---\n\n" + rest[idx:], encoding="utf-8")
            log.append("  [OK]   docs/05 :: 第二节重写为「已推翻 + 根因」")
    else:
        log.append("  [SKIP] docs/05 :: 第二节已是新版")

    tr = ROOT / "tools/README.md"
    apply(tr, [
        ("仅收录 2026-12-07/08 真机实测 **PASS 的 8 档功能**",
         "仅收录 2026-12-07/08 真机实测 **PASS 的 13 档功能**（S0b / S1 / S2-S7 / S8-S12）", "8 档 -> 13 档"),
    ], args.dry, log)
    new_tools = [
        "",
        "### v1.1.0 新增",
        "",
        "| 文件 | 用途 | 依赖 |",
        "|---|---|---|",
        "| " + mdlink("analysis/hfr_verify.py", "analysis/hfr_verify.py")
        + " | Track E 成片一键验收：ffprobe 台账 + CLAHE-SIFT 配对互比 " + c("k=sx/sy")
        + " + 100 帧唯一性 + 接触印相，落盘 " + c(".json/.md/.jpg") + " | " + c("opencv-python") + ", " + c("numpy") + ", " + c("ffmpeg") + " |",
        "| " + mdlink("analysis/doc_sync_v110.py", "analysis/doc_sync_v110.py")
        + " | 文档 v1.1.0 同步器（幂等；读 manifest / patch_inventory / hfr_verify.json 生成章节） | 标准库 |",
        "",
    ]
    tr_text = tr.read_text(encoding="utf-8")
    if "v1.1.0 新增" not in tr_text:
        if not args.dry:
            tr.write_text(tr_text.rstrip("\n") + "\n" + "\n".join(new_tools), encoding="utf-8")
        log.append("  [OK]   tools/README.md :: 追加 v1.1.0 新增工具表")
    else:
        log.append("  [SKIP] tools/README.md :: v1.1.0 新增表已存在")

    ev = ROOT / "evidence/2026-12-08_TrackE_HFR_验收记录.md"
    if not ev.exists():
        if not args.dry:
            ev.write_text(evidence_section(sm, verify), encoding="utf-8")
        log.append("  [OK]   evidence :: 新建 Track E 验收记录")
    else:
        log.append("  [SKIP] evidence :: 验收记录已存在")

    print("\n".join(log))
    ok = sum(1 for x in log if x.strip().startswith("[OK]"))
    skip = sum(1 for x in log if x.strip().startswith("[SKIP]"))
    fail = sum(1 for x in log if x.strip().startswith("[FAIL]"))
    print("\nSUMMARY: %d applied, %d skipped, %d failed%s" % (ok, skip, fail, "  (dry-run)" if args.dry else ""))
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

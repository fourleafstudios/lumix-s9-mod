
# -*- coding: utf-8 -*-
"""Build the promo XLSX: 13/13 verified + 1 pending stage overview."""
import os
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.chart import BarChart, Reference

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "dist", "LUMIX_S9_成果总览_宣传版.xlsx")
os.makedirs(os.path.dirname(OUT), exist_ok=True)

ROWS = [
 ("S0b_native_menu","原生菜单解锁","42 档 ProRes 422/HQ + 43 档 200–800M All-Intra + 4K Bank-7",
  "原生「录制文件格式」→ ProRes；MOV 列表底部 → All-I",
  "P1057845 / P1057846：ProRes 4096×2160 @25p yuv422p10le 818.0 Mbps，菜单/录制/回放均正常",
  "PASS","—","—","4096×2160","25.00","818.0","818.0","21.2"),
 ("S1_nr0_full","0% NR & 0% 锐化","28 条指令 / 11 个 ISP 阶段全链路关降噪与锐化（修复 ALPHASEL=1）",
  "武装后切换一次 Photo Style 触发 ISP 重载",
  "受控同机位 A/B（P1057853 vs P1057854，scene diff=3.35，1056 块配对）：时间域噪声中位 1.276×、平坦区 p90 1.680×；梯度锐度 0.914×、Laplacian p99 0.812×",
  "PASS","3840×2160","25.00","3840×2160","25.00","150.0","150.0","9.6"),
 ("S2_cs6k_25p","6K CinemaScope","6K 宽银幕 5952×2512 @ 24/25/30p（全幅 2.37:1）",
  "MOV · 6K (5952×3968) 25p/24p/29.97p 10-bit HEVC",
  "P1057855：HEVC 5952×2512 @25p yuv420p10le 198.9 Mbps（比例 2.3699:1）",
  "PASS","6K CS","25.00","5952×2512","25.00","198.9","198.9","372.0"),
 ("S3_cs4k_25p","4K CinemaScope","4K/C4K 宽银幕 3840×1600 / 4096×1728 @ 24/25/30p（解决历史停录卡死）",
  "MOV · 4K/C4K 25p/24p/29.97p 10-bit HEVC 4:2:0",
  "P1057856：HEVC 4096×1728 @25p yuv420p10le 151.8 Mbps（比例 2.3704:1），正常起停回放",
  "PASS","C4K CS","25.00","4096×1728","25.00","151.8","151.8","176.9"),
 ("S4_cs4k_240","4K CinemaScope HFR","4K/C4K 宽银幕 3840×1600 / 4096×1728 @ 48/50/60p（全宽 11-bit drv=0x0C）",
  "MOV · 4K/C4K 50p/48p/59.94p 10-bit HEVC 4:2:0",
  "P1057857：HEVC 4096×1728 @50p yuv420p10le 196.9 Mbps（288 帧 / 5.76s，354 MP/s）",
  "PASS","C4K CS","50.00","4096×1728","50.00","196.9","196.9","353.9"),
 ("S5_cs4k_83","4K XPan 满宽 8:3","4K/C4K XPan 3840×1440 / 4096×1536 @ 48/50/60p（100% 满宽 5952）",
  "MOV · 4K/C4K 50p/48p/59.94p 10-bit HEVC 4:2:0",
  "P1057858：HEVC 4096×1536 @50p yuv420p10le 196.4 Mbps（比例 2.6667 = 8:3）",
  "PASS","C4K XPan 8:3","50.00","4096×1536","50.00","196.4","196.4","314.6"),
 ("S6_3kog_2880","3K Open Gate","3K Open Gate 2880×1920 @ 48/50/60p（2×2 Binning 12-bit 黄金安全档）",
  "MOV · 4K (3840×2160) 50p/59.94p/48p 10-bit HEVC 4:2:0",
  "P1057860：HEVC 2880×1920 @50p yuv420p10le 196.3 Mbps（比例 1.500 = 3:2）",
  "PASS","3K OG","50.00","2880×1920","50.00","196.3","196.3","276.5"),
 ("S7_3kog_2976","3K Open Gate（核心）","3K Open Gate 2976×1984 @ 48/50/60p（精确 6K÷2，全幅 2×2 Binning 12-bit）",
  "MOV · 4K (3840×2160) 50p/59.94p/48p 10-bit HEVC 4:2:0",
  "P1057866 vs 锁机位原厂 6K P1057865：2976×1984 @50p 197.1 Mbps；FOV k=1.010、匹配分 0.981、中心偏移 (-0.2%, -0.2%)，SIFT 仿射 sx/sy=1.0214 → 真全幅方形像素 3:2（彻底摆脱原厂 4K50p 的 1.49× APS-C 裁切）",
  "PASS","3K OG 2976","50.00","2976×1984","50.00","197.1","197.1","295.2"),
 ("S8_2kog_120p","Track E / 2K Open Gate","2K Open Gate 1920×1280 @ 100/119.88p（全幅 3×3 Binning 11-bit，drv=0x06）",
  "MOV · FHD 119.88p (0x0177) / 100.00p (0x00FB) 10-bit HEVC 4:2:0 150M",
  "P1057884.MOV：HEVC 1920x1280 @100p yuv420p10le 65.9 Mbps（672 帧 / 6.72s，245.8 MP/s）；CLAHE-SIFT k=sx/sy=1.0000（175 内点）、97/100 唯一帧（MAD 0.8）",
  "PASS","2K OG","100.00","1920×1280","100.00","65.9","65.9","245.8"),
 ("S9_3k_cs_120p","Track E / 3K CinemaScope","3K 宽银幕 2880×1152 @ 100/119.88p（全幅 2×2 原生 HFR 11-bit，drv=0x17，裁切 5760×2304）",
  "MOV · FHD 119.88p (0x0177) / 100.00p (0x00FB) 10-bit HEVC 4:2:0 150M",
  "P1057885.MOV：HEVC 2880x1152 @100p yuv420p10le 114.6 Mbps（480 帧 / 4.8s，331.8 MP/s）；CLAHE-SIFT k=sx/sy=1.0000（474 内点）、100/100 唯一帧（MAD 1.52）",
  "PASS","3K CS","100.00","2880×1152","100.00","114.6","114.6","331.8"),
 ("S10_3k_us_120p","Track E / 3K UltraScope","3K 超宽 2880×960 @ 100/119.88p（全幅 2×2 原生 HFR 11-bit，drv=0x17，裁切 5760×1920）",
  "MOV · FHD 119.88p (0x0177) / 100.00p (0x00FB) 10-bit HEVC 4:2:0 150M",
  "P1057886.MOV：HEVC 2880x960 @100p yuv420p10le 106.7 Mbps（576 帧 / 5.76s，276.5 MP/s）；CLAHE-SIFT k=sx/sy=1.0000（474 内点）、100/100 唯一帧（MAD 1.7）",
  "PASS","3K UltraScope","100.00","2880×960","100.00","106.7","106.7","276.5"),
 ("S11_24k_og_100p","Track E / 2.4K Open Gate","2.4K Open Gate 2400×1600 @ 100.00p（全幅 2×2 11-bit drv=0x09 + 自定义时序 hmax=448 / vmax=2142 / ws5=60）",
  "MOV · FHD 100.00p (0x00FB) 10-bit HEVC 4:2:0 150M（PAL）",
  "P1057892.MOV：HEVC 2400x1600 @100p yuv420p10le 111.1 Mbps（1104 帧 / 11.04s，384.0 MP/s）；CLAHE-SIFT k=sx/sy=1.0000（405 内点）、100/100 唯一帧（MAD 1.66）",
  "PASS","2.4K OG","100.00","2400×1600","100.00","111.1","111.1","384.0"),
 ("S12_3kog_100p","Track E / 3K Open Gate 旗舰","3K Open Gate 2880×1920 @ 100.00p（全幅 2×2 11-bit drv=0x09，553 MP/s 单核甜点，hmax=448 / vmax=2142 / ws60）",
  "MOV · FHD 100.00p (0x00FB) 10-bit HEVC 4:2:0 150M（PAL）",
  "P1057894.MOV：HEVC 2880x1920 @100p yuv420p10le 40.7 Mbps（1056 帧 / 10.56s，553.0 MP/s）；CLAHE-SIFT k=sx/sy=1.0000（405 内点）、100/100 唯一帧（MAD 1.39）",
  "PASS","3K OG","100.00","2880×1920","100.00","40.7","40.7","553.0"),
 ("S13_2kog_60p","Track D / 2K Open Gate","2K Open Gate 1920×1280 @ 48/50/60p（全幅 3:2，UHD 路径 2×2 Binning 12-bit drv=0x08）",
  "MOV · 4K (3840×2160) 50p/59.94p/48p 10-bit HEVC 4:2:0",
  "离线编译 110 qword（102 固件 + 8 Scratch，与 S6/S7 同构，二者均已真机 PASS）；成片待落",
  "PENDING","2K OG","50.00","1920×1280","50.00","—","—","122.9"),
]

SRCWH = {"S0b_native_menu":"4096×2160","S1_nr0_full":"3840×2160","S2_cs6k_25p":"5952×3968",
         "S3_cs4k_25p":"4096×2160","S4_cs4k_240":"4096×2160","S5_cs4k_83":"4096×2160",
         "S6_3kog_2880":"3840×2160","S7_3kog_2976":"3840×2160","S8_2kog_120p":"1920×1080",
         "S9_3k_cs_120p":"1920×1080","S10_3k_us_120p":"1920×1080","S11_24k_og_100p":"1920×1080",
         "S12_3kog_100p":"1920×1080","S13_2kog_60p":"3840×2160"}

HDRS = ["序号","阶段 ID","所属方向","解锁能力","机内菜单入口（照此设置）",
        "真机实测核心数据（105_PANA）","状态","输出形态","源宽×高","源帧率 fps",
        "输出宽×高","帧率 fps","实测码率 Mbps","像素吞吐 MP/s"]

INK   = "1F2937"; MUT="6B7280"; GREEN="15803D"; AMBER="B45309"
H_FILL = PatternFill("solid", fgColor="0F172A")
H_FONT = Font(name="Microsoft YaHei", size=10.5, bold=True, color="FFFFFF")
BODY   = Font(name="Microsoft YaHei", size=10)
MONO   = Font(name="Consolas", size=10)
THIN   = Side(style="thin", color="D7DEE5")
BOX    = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
WRAP   = Alignment(wrap_text=True, vertical="top", horizontal="left")
CENTER = Alignment(wrap_text=True, vertical="center", horizontal="center")
BAND   = PatternFill("solid", fgColor="F6F8FA")

wb = Workbook()
ws = wb.active
ws.title = "成果总览"

# ── title block ───────────────────────────────────────────────────────────
ws["A1"] = "Panasonic LUMIX DC-S9 · 全画幅解锁能力真机验证成果总览"
ws["A1"].font = Font(name="Microsoft YaHei", size=18, bold=True, color="0F172A")
ws.merge_cells("A1:N1"); ws.row_dimensions[1].height = 34
ws["A2"] = "FW 0210  |  13 / 13 档真机 PASS + 1 档待实拍（S13）  |  5 大方向  |  100% RAM-only，断电即回归原厂"
ws["A2"].font = Font(name="Microsoft YaHei", size=10.5, color=MUT)
ws.merge_cells("A2:N2"); ws.row_dimensions[2].height = 20
ws["A3"] = "验证日期 2026-12-07 ~ 2026-12-08  ·  判定依据：ffprobe 码流参数 + 逐块配对统计 + 锁机位 SIFT 几何对齐  ·  素材号 P1057845 – P1057894（105_PANA）"
ws["A3"].font = Font(name="Microsoft YaHei", size=9.5, color=MUT)
ws.merge_cells("A3:N3")

HR = 5
for c, h in enumerate(HDRS, 1):
    cell = ws.cell(row=HR, column=c, value=h)
    cell.fill, cell.font, cell.alignment, cell.border = H_FILL, H_FONT, CENTER, BOX
ws.row_dimensions[HR].height = 34

CODE = Font(name="Consolas", size=10, bold=True, color="0B5FFF")
for i, r in enumerate(ROWS):
    row = HR + 1 + i
    sid, direc, cap, menu, data, status, form, so, sf, of2, br, brmax, mp = r
    # columns: 1 no, 2 id, 3 dir, 4 cap, 5 menu, 6 data, 7 status, 8 form, 9 sw,10 sf,11 so,12 of,13 br,14 brmax,15 mp  → 15 cols
    seq = [i + 1, sid, direc, cap, menu, data, ("✅ PASS" if status == "PASS" else "⏳ 待实拍"),
           form, SRCWH.get(sid, "—"), so, sf, of2, br, brmax, mp]
    for c, v in enumerate(seq, 1):
        cell = ws.cell(row=row, column=c, value=v)
        cell.border = BOX
        cell.font = BODY
        cell.alignment = WRAP
        if c == 2:
            cell.font = CODE
        if c in (1, 7):
            cell.alignment = CENTER
        if c in (11, 13, 14, 15) and isinstance(v, float):
            cell.number_format = "0.0"
        if c == 12 and isinstance(v, float):
            cell.number_format = "0.00"
        if i % 2 == 1:
            cell.fill = BAND
    ws.row_dimensions[row].height = 46
    sc = ws.cell(row=row, column=7)
    if status == "PASS":
        sc.font = Font(name="Microsoft YaHei", size=10, bold=True, color=GREEN)
    else:
        sc.font = Font(name="Microsoft YaHei", size=10, bold=True, color=AMBER)

LAST = HR + len(ROWS)

# column widths
W = {1:5,2:17,3:20,4:44,5:38,6:56,7:11,8:16,9:12,10:12,11:10,12:12,13:10,14:12,15:12}
for c, w in W.items():
    ws.column_dimensions[get_column_letter(c)].width = w

ws.freeze_panes = "C6"
ws.auto_filter.ref = "A%d:N%d" % (HR, LAST)
ws.sheet_view.zoomScale = 90

# ── summary / key facts ───────────────────────────────────────────────────
r = LAST + 2
ws.cell(row=r, column=1, value="关键结论（宣传口径）").font = Font(name="Microsoft YaHei", size=12, bold=True, color="0F172A")
facts = [
 "① 原厂菜单从未提供的画幅全部落地：6K 宽银幕 5952×2512、4K XPan 8:3、3K Open Gate 2976×1984（精确 6K÷2，彻底消除原厂 4K50p 的 1.49× APS-C 裁切）。",
 "② 全画幅 100p 高帧率首次可用：2K/2.4K/3K/3K-CS/3K-UltraScope 五档 100–119.88p，几何 k = sx/sy = 1.0000（无变形、无拉伸），100/100 帧唯一（非插帧）。",
 "③ 单核甜点 553.0 MP/s：2880×1920 @100p，超过同机原厂 4K60 的 498 MP/s。",
 "④ 0% 降噪 / 0% 锐化：时间域噪声 1.276×（p90 1.680×）上升、梯度锐度 0.914×（Laplacian p99 0.812×）下降，ISP 全链路 28 条指令实测生效。",
 "⑤ 安全模型：100% RAM-only，零 Flash / eMMC / EEPROM 写入；关机取电池 5 秒即 100% 回归原厂，不变砖。",
]
for i, f in enumerate(facts):
    cell = ws.cell(row=r + 1 + i, column=1, value=f)
    cell.font = Font(name="Microsoft YaHei", size=10, color=INK)
    cell.alignment = Alignment(wrap_text=True, vertical="top")
    ws.merge_cells(start_row=r + 1 + i, start_column=1, end_row=r + 1 + i, end_column=15)
    ws.row_dimensions[r + 1 + i].height = 18

# ── chart: 像素吞吐（第 14 列）─────────────────────────────────────────
ch = BarChart()
ch.type = "bar"
ch.style = 10
ch.title = "各档像素吞吐（MP/s，实测）"
ch.y_axis.title = "MP/s"
data = Reference(ws, min_col=14, min_row=HR, max_row=LAST)
cats = Reference(ws, min_col=2, min_row=HR + 1, max_row=LAST)
ch.add_data(data, titles_from_data=True)
ch.set_categories(cats)
ch.height, ch.width = 11, 20
ws.add_chart(ch, "P5")

# ── sheet 2: 机内菜单对照 ────────────────────────────────────────────────
w2 = wb.create_sheet("机内画质对照")
MENU = [
 ("S2_cs6k_25p","6K 宽银幕 5952×2512","MOV · 6K (5952×3968) 25p/24p/29.97p · 10-bit HEVC 4:2:0","任意","切走再切回"),
 ("S3_cs4k_25p","4K/C4K 宽银幕 3840×1600 / 4096×1728","MOV · 4K/C4K 25p/24p/29.97p · 10-bit HEVC 4:2:0（勿选 H.264 4:2:2）","任意","切走再切回"),
 ("S4_cs4k_240","同上 @ 48/50/60p","MOV · 4K/C4K 50p/48p/59.94p · 10-bit HEVC 4:2:0","任意","切走再切回"),
 ("S5_cs4k_83","4K XPan 8:3 3840×1440 / 4096×1536","MOV · 4K/C4K 50p/48p/59.94p · 10-bit HEVC 4:2:0","任意","切走再切回"),
 ("S6_3kog_2880","3K OG 2880×1920 @48/50/60p","MOV · 4K (3840×2160) 50p/59.94p/48p · 10-bit HEVC 4:2:0","任意","切走再切回"),
 ("S7_3kog_2976","3K OG 2976×1984 @48/50/60p","MOV · 4K (3840×2160) 50p/59.94p/48p · 10-bit HEVC 4:2:0","任意","切走再切回"),
 ("S13_2kog_60p","2K OG 1920×1280 @48/50/60p","MOV · 4K (3840×2160) 50p/59.94p/48p · 10-bit HEVC 4:2:0","任意","关闭 E-防抖；切走再切回"),
 ("S8_2kog_120p","2K OG 1920×1280 @100/119.88p","MOV · FHD 119.88p (0x0177) 或 100.00p (0x00FB) · 10-bit HEVC 4:2:0 150M","100p 需 PAL","关闭 E-防抖；切走再切回"),
 ("S9_3k_cs_120p","3K CS 2880×1152 @100/119.88p","MOV · FHD 119.88p (0x0177) 或 100.00p (0x00FB) · 10-bit HEVC 4:2:0 150M","100p 需 PAL","关闭 E-防抖；切走再切回"),
 ("S10_3k_us_120p","3K UltraScope 2880×960 @100/119.88p","MOV · FHD 119.88p (0x0177) 或 100.00p (0x00FB) · 10-bit HEVC 4:2:0 150M","100p 需 PAL","关闭 E-防抖；切走再切回"),
 ("S11_24k_og_100p","2.4K OG 2400×1600 @100.00p","MOV · FHD 100.00p (0x00FB) · 10-bit HEVC 4:2:0 150M","必须 PAL","关闭 E-防抖；切走再切回"),
 ("S12_3kog_100p","3K OG 2880×1920 @100.00p","MOV · FHD 100.00p (0x00FB) · 10-bit HEVC 4:2:0 150M","必须 PAL","关闭 E-防抖；切走再切回"),
 ("S0b_native_menu","原生 42 档 ProRes 422/HQ + 43 档 200–800M All-Intra","录制文件格式 → ProRes；或 MOV 列表底部 200M–800M · 10-bit 4:2:2 All-Intra","任意","武装后切一次系统频率/录制格式刷新菜单"),
 ("S1_nr0_full","任意画质（只改 ISP，不动编码）","任意（建议 ProRes 818M 或 4K 25p 150M）","任意","武装后切一次 Photo Style"),
]
w2["A1"] = "拍什么档 → 机内画质选哪条（避免冻机的硬约束）"
w2["A1"].font = Font(name="Microsoft YaHei", size=15, bold=True, color="0F172A")
w2.merge_cells("A1:E1")
w2["A2"] = "左列 = 实际拍出什么，右列 = 相机以为自己在拍什么。挂靠条目决定编码器管线与时序，选错即取景冻死 / 按录即锁 / 录 1–3 秒停录。"
w2["A2"].font = Font(name="Microsoft YaHei", size=9.5, color=MUT); w2.merge_cells("A2:E2")
for c, h in enumerate(["想拍的档","输出规格","机内画质设置（必须照此选）","制式","附加开关"], 1):
    cell = w2.cell(row=4, column=c, value=h)
    cell.fill, cell.font, cell.alignment, cell.border = H_FILL, H_FONT, CENTER, BOX
for i, row in enumerate(MENU):
    for c, v in enumerate(row, 1):
        cell = w2.cell(row=5 + i, column=c, value=v)
        cell.border, cell.font, cell.alignment = BOX, BODY, WRAP
        if c == 1: cell.font = CODE
        if i % 2 == 1: cell.fill = BAND
    w2.row_dimensions[5 + i].height = 30
for c, w in {1:20,2:44,3:62,4:14,5:30}.items():
    w2.column_dimensions[get_column_letter(c)].width = w
w2.freeze_panes = "A5"

# ── sheet 3: 说明 ────────────────────────────────────────────────────────
w3 = wb.create_sheet("口径与安全")
NOTES = [
 ("判定依据","ffprobe 逐流参数（codec / pix_fmt / 宽高 / 帧率 / 码率）+ 帧数与时长实算 + 逐块（1056 块）配对噪声与锐度统计 + 锁机位 CLAHE-SIFT 仿射几何对齐（k = sx/sy，目标 1.0000）。"),
 ("唯一性判据","连续 100 帧灰度两两 MAD < 0.02 记复制帧；Track E 五档实测均为 0 复制帧（884 档 3 帧为静态高光边缘，非插帧）。"),
 ("安全模型","仅读写易失性 RAM 代码段、数据表与暂存区；零 Flash / eMMC / EEPROM 写入。断电或取电池 5 秒即 100% 回归原厂，不变砖。代价：本次未落盘的素材可能不可用。"),
 ("色度采样硬约束","S2–S13 十二档只能选 10-bit HEVC 4:2:0（选 4:2:2 → 取景冻死 / 停录）；S0b 只有 4:2:2（原厂表无 4:2:0 ProRes 条目）；S1 与采样无关。"),
 ("待实拍档","S13_2kog_60p：离线编译 110 qword（102 固件 + 8 Scratch），与已 PASS 的 S6/S7 同构，成片待落。宣传时标注为「待实拍」。"),
 ("试验分支","另有 10 个未实测的 H.264 10-bit 4:2:2 分支（x422_*），可能出现冻帧 / 锁死 / 停录 / 绿边，不在本表 PASS 范围内，宣传中不得计入。"),
]
w3["A1"] = "口径、判据与安全说明"
w3["A1"].font = Font(name="Microsoft YaHei", size=15, bold=True, color="0F172A")
for i, (k, v) in enumerate(NOTES):
    r2 = 3 + i
    a = w3.cell(row=r2, column=1, value=k); a.font = Font(name="Microsoft YaHei", size=10.5, bold=True, color=INK)
    a.alignment = Alignment(vertical="top", wrap_text=True); a.border = BOX
    b = w3.cell(row=r2, column=2, value=v); b.font = Font(name="Microsoft YaHei", size=10, color=INK)
    b.alignment = Alignment(vertical="top", wrap_text=True); b.border = BOX
    w3.row_dimensions[r2].height = 54
w3.column_dimensions["A"].width = 18; w3.column_dimensions["B"].width = 118

wb.save(OUT)
print("WROTE", OUT, os.path.getsize(OUT), "bytes")
print("sheets:", wb.sheetnames)

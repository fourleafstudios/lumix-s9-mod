#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import re, os, collections
F = r"D:/DSH/work/magiclumix/22_设备文件系统_ROOTFS/根A_rootfs1/etc/menuxml/MC8259_allmenu.xml"
OUT = r"D:/DSH/work/lumix-s9-mod/docs/17_可直接菜单解锁清单_TrackF.md"
txt = open(F, encoding="utf-8", errors="replace").read()
def attrs(s): return dict(re.findall(r'([a-zA-Z_][\w/\-]*)\s*=\s*"([^"]*)"', s))
items=[attrs(x) for x in re.findall(r"<item\b([^>]*)>", txt)]
photo_types = {
 "drivemode":"驱动模式(单张/连拍/HRS/间隔/定时)",
 "selftimer":"定时自拍(drivemode)",
 "hrs_handheld":"HRS 手持合成 开/关",
 "hrs_quality":"HRS 画质(auto/fine/raw/raw_fine=合成RAW)",
 "hrs_pictsize":"HRS 像素尺寸(xl/ll)",
 "hrs_simul_rec":"HRS 同步记录",
 "hrs_wait_time":"HRS 等待时间(1/8..30s)",
 "hrs_is_mode":"HRS IS 模式(mode1/2)",
 "bracket":"包围(曝光/焦点/WB/画幅)",
 "bracket_exposure_step":"包围曝光步长(3/5/7张 x 1/3,2/3,1EV)",
 "bracket_exposure_sequence":"包围曝光顺序(center/asc)",
 "bracket_exposure_shoot_type":"包围连拍方式(single/burst)",
 "bracket_focal_shoot_num":"变焦包围张数(3/5/all)",
 "bracket_focus_step":"焦点包围步长(1..10)",
 "bracket_focus_shoot_num":"焦点包围张数",
 "bracket_focus_sequence":"焦点包围顺序",
 "bracket_wb":"白平衡包围",
 "photostyle":"PhotoStyle(含 HLG/VLog/LUT/custom)",
}
grp=collections.defaultdict(list)
for a in items:
    ct=a.get("cmd_type",""); cv=a.get("cmd_value",""); iid=a.get("id","")
    if ct in photo_types: grp[ct].append((iid,cv))
def vals(ct):
    cvs=[]
    for iid,cv in grp[ct]:
        if cv and cv not in cvs: cvs.append(cv)
    return cvs
L=[]
L.append("# DC-S9 · 可直接在菜单解锁的拍照能力清单（Track F / 菜单原生）\n")
L.append("来源：MC8259_allmenu.xml（menuset model=S9 version=2.0 date=20260624，共 %d 个 menu item，单一 menuset，逐项无 enable/visible/condition 门控属性）。\n" % len(items))
L.append("判定口径：cmd_mode=setsetting + cmd_type 落在拍照设置族 → 这些就是相机菜单本身可设、无需任何补丁/注入的内容。\n")
L.append("## 一、菜单原生可解锁（直接可设）\n")
L.append("| 能力 | cmd_type | 可直接设置的值 |")
L.append("|---|---|---|")
for ct,desc in photo_types.items():
    vs=vals(ct)
    if vs:
        tail = (" …" if len(vs)>14 else "")
        L.append("| %s | %s | %s |" % (desc, ct, ", ".join(vs[:14]) + tail))
L.append("\n## 二、非菜单项（S9 菜单 XML 内无 item、drivemode 也无此值）\n")
L.append("| 能力 | 状态 | 实际可达通道 |")
L.append("|---|---|---|")
L.append("| HDR Still | 固件已实现，菜单无入口 | 服务模式 debug shell rec_test 8（真机已出 JPEG）或 psm 注入 |")
L.append("| 多重曝光 multi_expo | 固件已实现，菜单无入口 | rec_test 3（真机已验证进入包围） |")
L.append("| 4K / 6K Photo | psm 识别 NET_DATA_SETTING_TYPE_4K_PHOTO/_6K4K_PHOTO，菜单无入口 | psm /flow/xml/control 注入 |")
L.append("| Live Composite | psm 有 live_composite + 06 lighten blend，菜单无入口 | psm 注入 + 06 混合引擎 |")
L.append("| HLG Photo 计算模式 | 菜单只有 HLG 静态 PhotoStyle(ph_sty_hlg) | psm NET_DATA_SETTING_TYPE_HLG_PHOTO |")
L.append("\n## 三、结论与优先级\n")
L.append("- 「优先菜单解锁」的现实集合 = 上表一：HRS（含合成 RAW）、包围曝光/焦点/WB/画幅包围、PhotoStyle（HLG/VLog/LUT/custom）、定时/间隔。全部菜单直设、零补丁、断电复原。\n")
L.append("- 计算模式族（HDR/多曝/4K-6K Photo/Live Composite）不是 S9 菜单项，无法『直接在菜单』出现；HDR/多曝走 debug shell，4K/LiveComposite/HLG 计算需 psm 注入（要求 psm 网络可达）。\n")
L.append("- 若要它们成为真正的『菜单条目』，须向 psm 推送自定义 allmenu XML（PsmCmd_JsonXmlStart），追加对应 cmd_type 的 item —— 依赖相机 USB 网络(NCM/Gateway NC Adapter)起来。\n")
open(OUT,"w",encoding="utf-8").write("\n".join(L))
print("wrote:", OUT, os.path.getsize(OUT), "bytes")
print("menu-native photo cmd_types:", len([k for k in photo_types if vals(k)]))
for ct,desc in photo_types.items():
    if vals(ct): print("  %s: %d values" % (ct, len(vals(ct))))
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import re, sys, collections, os
F = r"D:/DSH/work/magiclumix/22_设备文件系统_ROOTFS/根A_rootfs1/etc/menuxml/MC8259_allmenu.xml"
txt = open(F, encoding="utf-8", errors="replace").read()
items = re.findall(r"<item\b([^>]*)>", txt)
print("total <item>:", len(items))
def attrs(s):
    return dict(re.findall(r'([a-zA-Z_][\w\-]*)\s*=\s*"([^"]*)"', s))
keys = collections.Counter()
for it in items:
    for k in attrs(it): keys[k]+=1
print("attr keys:", dict(keys))
# gate-ish attributes
gate = {k for k in keys if re.search(r"enable|visib|disab|cond|model|disp|hide|supp|lock|restrict", k, re.I)}
print("gate-ish attr keys:", sorted(gate))
# photo-related items
KW = re.compile(r"hdr|composite|multi_?expo|4k_?photo|6k4k|lighten|_hrs|hrs_|still|raw_expo|bracket|focus_stack|post_focus|_photo", re.I)
print("\n=== photo-related <item id=...> ===")
for it in items:
    a = attrs(it)
    iid = a.get("id","")
    if KW.search(iid) or KW.search(a.get("cmd_value","")) or KW.search(a.get("title_id","")):
        extra = {k:v for k,v in a.items() if k in gate or k in ("cmd_mode","cmd_type","cmd_value")}
        print(iid, "|", extra)
print("\n=== any items carrying gate attrs (whole file) ===")
n=0
for it in items:
    a=attrs(it)
    g={k:v for k,v in a.items() if k in gate}
    if g:
        n+=1
        if n<=40: print(a.get("id","?"), g)
print("items with gate attrs:", n)

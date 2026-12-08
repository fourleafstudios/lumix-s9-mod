#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import glob, re, os, collections
roots = glob.glob(r"D:/DSH/work/magiclumix/22_设备文件系统_ROOTFS/*/etc/menuxml/*_allmenu.xml")
print("menuxml files:", len(roots))
def attrs(s): return dict(re.findall(r'([a-zA-Z_][\w/\-]*)\s*=\s*"([^"]*)"', s))
# compute-mode keywords we're hunting as MENU items
KW = re.compile(r"4k_?photo|6k4k|6k_?4k|live_?composite|lighten|hdr_?still|multi_?expo|post_?focus|focus_?stack|drivemode|handheld|_hdr\b|hdr\b", re.I)
hits = collections.defaultdict(list)   # key -> list of (filebase, id, cmd_type, cmd_value)
files = {}
for f in roots:
    try: txt=open(f,encoding="utf-8",errors="replace").read()
    except: continue
    base=os.path.basename(f)
    m=re.search(r'<menuset\s+model="([^"]*)"', txt)
    model=m.group(1) if m else "?"
    files[base]=model
    for it in re.findall(r"<item\b([^>]*)>", txt):
        a=attrs(it); iid=a.get("id",""); ct=a.get("cmd_type",""); cv=a.get("cmd_value","")
        blob=" ".join([iid,ct,cv])
        if KW.search(iid) or KW.search(ct) or KW.search(cv):
            # focus on drive-mode / compute items
            if re.search(r"4k_?photo|6k4k|6k_?4k|live_?composite|lighten|hdr_?still|multi_?expo|post_?focus|focus_?stack", blob, re.I) \
               or (ct=="drivemode"):
                hits[ct or "?"].append((base, model, iid, ct, cv))
print("\n=== menuset models ===")
for b,m in sorted(files.items()): print(f"  {b}: model={m}")
print("\n=== compute/drivemode items across all menusets ===")
seen=set()
for ct, lst in hits.items():
    for base,model,iid,ct2,cv in lst:
        k=(base,iid,cv)
        if k in seen: continue
        seen.add(k)
        print(f"  [{base} model={model}] id={iid} cmd_type={ct2} cmd_value={cv}")

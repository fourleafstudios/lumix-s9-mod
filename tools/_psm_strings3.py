import re
PSM="D:/DSH/work/magiclumix/22_设备文件系统_ROOTFS/根B_rootfs2/usr/pvc/bin/psm"
b=open(PSM,"rb").read()
def strings(b,minlen=3):
    out=[];cur=bytearray()
    for c in b:
        if 32<=c<127: cur.append(c)
        else:
            if len(cur)>=minlen: out.append(cur.decode("ascii","replace"))
            cur=bytearray()
    if len(cur)>=minlen: out.append(cur.decode("ascii","replace"))
    return out
S=strings(b)
def uniq(pred,limit=300):
    seen=[];ss=set()
    for s in S:
        if pred(s) and s not in ss: ss.add(s);seen.append(s)
    return seen[:limit]
print("=== NET types with LIVE/COMPOS/MULTI/NIGHT/HLG ===")
for s in uniq(lambda s: s.startswith("NET_DATA_SETTING_TYPE_") and any(k in s for k in ["LIVE","COMPOS","MULTI","HLG","NIGHT","HDR","LOOP"]),200): print(s)
print("\n=== composite / lighten / live tokens ===")
for s in uniq(lambda s: any(k in s.lower() for k in ["composit","lighten","加算"]) ,200): print(repr(s))
print("\n=== potential value tokens (drive/bracket) ===")
for s in uniq(lambda s: s in ("normal","burst","bracket","hrs","auto_bracket","off","on","single","continuous","self_timer","interval","stopmotion","6k","4k","16:9","4:3","3:2","1:1"),120): print(repr(s))
print("\n=== GetinfoMultiphoto / 4KphotoMarking cmd tags ===")
for s in uniq(lambda s: any(k in s for k in ["Multiphoto","4Kphoto","Multipic","<camcmd>","photo_format"]),200): print(repr(s))
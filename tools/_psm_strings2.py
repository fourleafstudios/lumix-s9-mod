import re
PSM="D:/DSH/work/magiclumix/22_设备文件系统_ROOTFS/根B_rootfs2/usr/pvc/bin/psm"
b=open(PSM,"rb").read()
def strings(b,minlen=4):
    out=[];cur=bytearray()
    for c in b:
        if 32<=c<127: cur.append(c)
        else:
            if len(cur)>=minlen: out.append(cur.decode("ascii","replace"))
            cur=bytearray()
    if len(cur)>=minlen: out.append(cur.decode("ascii","replace"))
    return out
S=strings(b)
def uniq(pred,limit=400):
    seen=[];ss=set()
    for s in S:
        if pred(s) and s not in ss:
            ss.add(s);seen.append(s)
    return seen[:limit]
KW=["4K","6K","PHOTO","BRACKET","HDR","HLG","RAW","LOOP","COMPOSITE","MULTI","NIGHT","SHOOT","HISPEED","INTERMITTENT","DRIVE","QUALITY","ASPECT","PICTSIZE","SELFTIMER","DECK"]
print("=== photo-relevant NET_DATA_SETTING_TYPE_* ===")
for s in uniq(lambda s: s.startswith("NET_DATA_SETTING_TYPE_") and any(k in s for k in KW),500): print(s)
print("\n=== cam.cgi literal strings ===")
for s in uniq(lambda s: "cam.cgi" in s or s.startswith("/cam"),200): print(repr(s))
print("\n=== tokens mentioning capture/rec/pict ===")
for s in uniq(lambda s: 4<=len(s)<=40 and s.islower() and any(k in s for k in ["capture","pictmode","recmode","startrec","stoprec","still","shutter"]),200): print(repr(s))
print("\n=== PsmCmd_* photo/multiphoto/4k/hdr/bracket/live/composite ===")
for s in uniq(lambda s: s.startswith("PsmCmd_") and any(k in s for k in ["Multiphoto","Multipic","4K","6K","Photo","Hdr","Bracket","Live","Composit","Drive","Recmode","Shoot","Capture","Still","Deck","Loop"]),300): print(s)
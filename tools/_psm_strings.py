import re
PSM="D:/DSH/work/magiclumix/22_设备文件系统_ROOTFS/根B_rootfs2/usr/pvc/bin/psm"
b=open(PSM,"rb").read()
def strings(b,minlen=5):
    out=[];cur=bytearray()
    for c in b:
        if 32<=c<127: cur.append(c)
        else:
            if len(cur)>=minlen: out.append(cur.decode("ascii","replace"))
            cur=bytearray()
    if len(cur)>=minlen: out.append(cur.decode("ascii","replace"))
    return out
S=strings(b)
def show(title,pred,limit=80):
    hits=[s for s in S if pred(s)]
    print("\n=== %s (%d) ==="%(title,len(hits)))
    seen=set()
    n=0
    for s in hits:
        if s in seen: continue
        seen.add(s); print(repr(s)); n+=1
        if n>=limit: print("... (truncated)"); break
show("endpoints /flow /remote /cam.cgi", lambda s: ("/flow/" in s or "/remote/" in s or "cam.cgi" in s or s.startswith("http") or s.startswith("GET ") or s.startswith("POST ")))
show("NET_DATA_SETTING_TYPE_*", lambda s: "NET_DATA_SETTING_TYPE_" in s, 200)
show("PsmCmd_*", lambda s: "PsmCmd_" in s or s.startswith("Psm"), 200)
show("xml/content-type tokens", lambda s: ("xml" in s.lower() and len(s)<40) or "application/" in s or "text/" in s, 120)
# -*- coding: utf-8 -*-
import re, json
PSM="D:/DSH/work/magiclumix/22_设备文件系统_ROOTFS/根B_rootfs2/usr/pvc/bin/psm"
b=open(PSM,"rb").read()
print("== R1 psm 协议面复核 ==")
# 1) 所有 cam.cgi?mode= 字面量
lits=sorted(set(x.decode() for x in re.findall(rb"cam\.cgi\?mode=[a-z]+", b)))
print("cam.cgi?mode= 字面量:", lits)
print("含 getsetting 字面量:", "cam.cgi?mode=getsetting" in lits)
# getsetting 相关串
gs=[m.start() for m in re.finditer(rb"getsetting", b)]
print("b'getsetting' 命中次数:", len(gs))
for j in gs[:6]:
    seg=b[max(0,j-40):j+60]
    print("  ctx@0x%X: %r"%(j, seg))
# 2) live_composite 上下文(判定是否 camcmd 值)
print("\n== R2 live_composite 上下文 ==")
for m in re.finditer(rb"live_composite[a-z_]*", b):
    j=m.start(); print("  %r @0x%X ctx=%r"%(m.group(),j,b[max(0,j-48):j+48]))
print("<camcmd>capture</camcmd> 存在:", b.find(b"<camcmd>capture</camcmd>")>=0)
print("<camcmd>live_composite_start</camcmd> 整串存在:", b.find(b"<camcmd>live_composite_start</camcmd>")>=0)
# 3) FEATURES 依赖的 TYPE 是否都在 psm
TYPES=["4K_PHOTO","4K_PHOTO_ASPECT","6K4K_PHOTO","HLG_PHOTO","PHOTO_FORMAT","RAW_BIT",
       "DRIVE_MODE","AUTO_BRACKET","BRACKET_HDR","BRACKET_TYPE","BRACKET_EXPOSURE",
       "BRACKET_EXPOSURE_STEP","BRACKET_EXPOSURE_SHOOT_TYPE","HRS_QUALITY","HRS_PICTSIZE",
       "4K_PHOTO_LOOP_REC","4KCROP","PHOTO_SIZE_BURST_SPEED"]
print("\n== R3 FEATURES 依赖 TYPE 在 psm ==")
miss=[]
for t in TYPES:
    n=len(re.findall(("NET_DATA_SETTING_TYPE_"+t).encode(), b))
    if n==0: miss.append(t)
    print("  %-28s x%d %s"%(t,n,"OK" if n else "MISSING"))
print("MISSING:", miss or "无")
# 4) camcmd 触发词存在性
print("\n== R4 camcmd 词复核 ==")
for w in ["capture","capture_cancel","pictmode","recmode","playmode","recstart","recstop","pushaf","live_composite_ready","live_composite_start","intermittentstart"]:
    n=len(re.findall(w.encode(),b)); print("  %-22s x%d"%(w,n))
print("\n== R5 docs/18 符号字节级复核 ==")
P06="D:/DSH/work/magiclumix/20_固件数据_FIRMWARE/分区06_压缩主程序LZ4解压_compress_pr_unpacked.bin"
P05="D:/DSH/work/magiclumix/20_固件数据_FIRMWARE/分区05_主程序_program.bin"
d6=open(P06,"rb").read(); d5=open(P05,"rb").read()
checks=[("vRecTest_TaskMain",0x209DA70,"P06"),("usage: rec_test",0x209D4C0,"P06"),
        ("ce_imgpipe_hdr_notify_msg",0x20E34E0,"P06"),("IM_HDR_Init",0x20E3D67,"P06"),
        ("M_HDR_SAVE_ALL",0x209C1FA,"P06"),("FSHDRDCTL",0x21B071F,"P06"),
        ("SEN.FSHD",0x21F41BF,"P06"),("multi_expo",0x209D540,"P06"),("hdr_still",0x209D5D8,"P06")]
allok=True
data={"P06":d6,"P05":d5}
for s,off,part in checks:
    ok = data[part][off:off+len(s)]==s.encode()
    allok &= ok
    print("  %-26s %s@0x%X %s"%(s,part,off,"TRUE" if ok else "MISMATCH"))
for s in [b"4K_PHOTO", b"4KphotoMarking"]:
    j=d5.find(s); print("  P05 %s -> %s"%(s.decode(), "off0x%X"%j if j>=0 else "ABSENT"))
print("docs/18 全部字节级复核:", "PASS" if allok else "FAIL")

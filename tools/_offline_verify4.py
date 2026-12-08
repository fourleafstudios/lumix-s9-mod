import re
FILES=[("P05","D:/DSH/work/magiclumix/20_固件数据_FIRMWARE/分区05_主程序_program.bin",0x10F925E00),
("P06","D:/DSH/work/magiclumix/20_固件数据_FIRMWARE/分区06_压缩主程序LZ4解压_compress_pr_unpacked.bin",0x11C336000),
("P09","D:/DSH/work/magiclumix/20_固件数据_FIRMWARE/分区09_启动后3副本_postboot3_r.bin",0x11ECF6000)]
PSM="D:/DSH/work/magiclumix/22_设备文件系统_ROOTFS/根B_rootfs2/usr/pvc/bin/psm"
data={n:(base,open(p,"rb").read()) for n,p,base in FILES}
psm=open(PSM,"rb").read()
TOK=["MULTI_EXPO","MultiExpo","multi_expo","LIGHTEN","Lighten","lighten","LIVE_COMPOSITE","LiveComposite","live_composite","Composite","composite","COMPOSITE","HDR_STILL","HdrStill","hdr_still","M_HDR_SAVE_ALL","M_HDR_SAVE_HDR"]
def cnt(b,t):
    t=t.encode();i=0;c=0;first=-1
    while True:
        j=b.find(t,i)
        if j<0:break
        if first<0:first=j
        c+=1;i=j+1
    return c,first
print("%-18s %-22s %-22s %-8s"%("token","P06(off/VA,count)","P05/P09","psm(cnt)"))
for t in TOK:
    def f(b,base):
        c,fo=cnt(b,t); return ("0x%X/0x%X x%d"%(fo,base+fo,c)) if c else "-"
    print("%-18s %-22s %-22s %-8s"%(t,f(data["P06"][1],data["P06"][0]),f(data["P05"][1],data["P05"][0])+"|"+f(data["P09"][1],data["P09"][0]),str(cnt(psm,t)[0])))
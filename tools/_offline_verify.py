import glob,os,re
FILES=[
 ("P05","D:/DSH/work/magiclumix/20_固件数据_FIRMWARE/分区05_主程序_program.bin",0x10F925E00),
 ("P06","D:/DSH/work/magiclumix/20_固件数据_FIRMWARE/分区06_压缩主程序LZ4解压_compress_pr_unpacked.bin",0x11C336000),
 ("P09","D:/DSH/work/magiclumix/20_固件数据_FIRMWARE/分区09_启动后3副本_postboot3_r.bin",0x11ECF6000),
]
PSM="D:/DSH/work/magiclumix/22_设备文件系统_ROOTFS/根B_rootfs2/usr/pvc/bin/psm"
data={}
for name,path,base in FILES:
    data[name]=(base,open(path,"rb").read())
psm=open(PSM,"rb").read()
def fa(b,tok,cap=6):
    t=tok.encode();out=[];i=0
    while True:
        j=b.find(t,i)
        if j<0:break
        out.append(j);i=j+1
        if len(out)>=cap:break
    return out
TOKENS=["vRecTest_TaskMain","REC_TEST_THREAD_DTQ","vRecTest_StartTestHrs","vRecTest_StartTestNormal","REC_TEST_TYPE_HDR","REC_TEST_TYPE_MULTI","1:auto_focus","2:normal_still","3:multi_expo","8:hdr_still","15:hrs","19:lighten","ce_imgpipe_hdr","IM_HDR_Init","M_HDR_EXPOSE_AUTO","multi_expo","hdr_still"]
print("==== per-token hits (part off VA) ====")
for tok in TOKENS:
    line=[]
    for name,(base,b) in data.items():
        for off in fa(b,tok):
            line.append("%s@0x%X(VA0x%X)"%(name,off,base+off))
    ph=fa(psm,tok)
    p=" psm@%s"%(",".join("0x%X"%x for x in ph)) if ph else ""
    print("%-24s %s%s"%(tok," ".join(line) if line else "-",p))
print("\n==== REC_TEST_TYPE_* set per part ====")
for name,(base,b) in data.items():
    s=sorted(set(x.decode() for x in re.findall(rb"REC_TEST_TYPE_[A-Z_]+",b)))
    if s: print(name,s)
print("\n==== usage block context ====")
for name,(base,b) in data.items():
    j=b.find(b"1:auto_focus")
    if j>=0:
        seg=b[j-4:j+260]
        print(name,"off 0x%X VA 0x%X"%(j,base+j))
        print(repr(seg))
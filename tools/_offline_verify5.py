PATH="D:/DSH/work/magiclumix/20_固件数据_FIRMWARE/分区06_压缩主程序LZ4解压_compress_pr_unpacked.bin"
BASE=0x11C336000
b=open(PATH,"rb").read()
def cnt(t):
    t=t.encode();i=0;c=0;fo=-1
    while True:
        j=b.find(t,i)
        if j<0:break
        if fo<0:fo=j
        c+=1;i=j+1
    return c,fo
for t in ["FSHDRDCTL","FSHDR","HDRDCTL","IM_HDR","SEN.FSHD","HDR_MODE","HdrExpose","M_HDR_EXPOSE_AUTO","M_HDR_SET_AUTO_POS_ON","M_HDR_SET_AUTO_POS_OFF","M_HDR_SAVE_ALL","M_HDR_SAVE_HDR"]:
    c,fo=cnt(t); print("%-24s x%-3d %s"%(t,c,("off0x%X VA0x%X"%(fo,BASE+fo)) if c else "-"))
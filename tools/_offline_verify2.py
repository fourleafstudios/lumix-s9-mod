import re
PATH="D:/DSH/work/magiclumix/20_固件数据_FIRMWARE/分区06_压缩主程序LZ4解压_compress_pr_unpacked.bin"
BASE=0x11C336000
b=open(PATH,"rb").read()
def allstr(pat):
    s=set()
    for m in re.finditer(pat,b):
        j=m.start()
        # expand to null-terminated printable ascii
        k=j
        while k<len(b) and 32<=b[k]<127 and k-j<64: k+=1
        s.add((b[j:k].decode("ascii","replace"), j))
    return sorted(s, key=lambda x:x[1])
print("=== vRecTest_StartTest* ===")
for s,j in allstr(rb"vRecTest_StartTest[A-Za-z_]+"):
    print("0x%X VA0x%X %s"%(j,BASE+j,s))
print("=== all vRecTest_* ===")
seen=set()
for s,j in allstr(rb"vRecTest_[A-Za-z_]+"):
    if s in seen: continue
    seen.add(s); print("0x%X VA0x%X %s"%(j,BASE+j,s))
print("=== name-table region 0x11E3D3378..0x11E3D36A0 (file off 0x209D378..) ===")
seg=b[0x209D300:0x209D6C0]
print(repr(seg))
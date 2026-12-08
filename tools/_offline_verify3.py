PATH="D:/DSH/work/magiclumix/20_固件数据_FIRMWARE/分区06_压缩主程序LZ4解压_compress_pr_unpacked.bin"
BASE=0x11C336000
b=open(PATH,"rb").read()
j=b.find(b"usage: rec_test")
print("usage block off=0x%X VA=0x%X"%(j,BASE+j))
seg=b[j:j+760]
# cut at first non-printable run after start
out=[]
for c in seg:
    if 32<=c<127 or c in (9,10,13): out.append(chr(c))
    else: out.append("|")
print("".join(out))
print("\n--- offsets ---")
for t in [b"hdr_still",b"multi_expo",b"lighten blend",b"[start] single mode test",b"vRecTest_StartTestNormalStill",b"vRecTest_TaskMain"]:
    j=b.find(t); print("%-30s off0x%X VA0x%X"%(t.decode("latin1"),j,BASE+j if j>=0 else 0))
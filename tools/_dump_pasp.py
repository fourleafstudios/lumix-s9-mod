
import os
b=open(os.environ['P09_PATH'],'rb').read()
lo=0x5D3700; hi=0x5D4120
seg=b[lo:hi]
# print as hex+ascii rows of 16
for off in range(0,len(seg),16):
    row=seg[off:off+16]
    asc=''.join(chr(c) if 32<=c<127 else '.' for c in row)
    print('%08X  %s  %s'%(lo+off,' '.join('%02x'%c for c in row),asc))

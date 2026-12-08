
import sys, struct
sys.path.insert(0,'tools')
import mlmode_s9 as M, _422_tables as T
_p,p06,_q,p09=M._load_bins(); BASE=0x11C336000
seen={}
for d,run in T.DESC_422_RUN.items(): seen.setdefault(run,[]).append(d)
print('run     n   native(w x h)   +0C  +10 +18 +1C +20 +2C(Mbps) +38  +3C +40')
for run,ds in sorted(seen.items()):
    va=ds[0]; v=struct.unpack('<24I',p06[va-BASE:va-BASE+0x60])
    # collect distinct (w,h) in run
    whs=set()
    for d in ds:
        vv=struct.unpack('<24I',p06[d-BASE:d-BASE+0x60]); whs.add((vv[1],vv[2]))
    print('%-7s %2d  %-14s  %2d  %2d  %2d  %2d  %2d  %4d  %4d  %2d  %3d'%(run,len(ds),','.join('%dx%d'%w for w in sorted(whs)),v[3],v[4],v[6],v[7],v[8],v[11]//1000000,v[14],v[15],v[16]))


import sys, struct
sys.path.insert(0,'tools')
import mlmode_s9 as M
_p,p06,_q,p09=M._load_bins()
BASE=0x11C336000
def region(lo,hi):
    return p06[lo-BASE:hi-BASE]
# 1) dump all 6 DESC slots fully
import mlmode_s9_422_exp as X
import _422_tables as T
print('--- DESC_422_RUN slots (51 descs) sample per run ---')
seen={}
for d,run in T.DESC_422_RUN.items():
    seen.setdefault(run,[]).append(d)
for run,ds in seen.items():
    print(run,'n=',len(ds),'first=',hex(ds[0]))
    va=ds[0]
    b=p06[va-BASE:va-BASE+0x60]
    v=struct.unpack('<24I',b)
    print('   ',' '.join('+%02X=%d'%(i*4,x) for i,x in enumerate(v)))
# 2) H.264 profile_idc presence in encoder region
enc_lo,enc_hi=0x11D500000,0x11D700000
r=region(enc_lo,enc_hi)
for pid,name in ((0x64,'High100'),(0x6E,'High110'),(0x7A,'High422-122'),(0xF4,'High444-244'),(0x4D,'Main77'),(0x42,'Baseline66')):
    c=r.count(bytes([pid]))
    print('profile_idc 0x%02X %-12s count=%d'%(pid,name,c))


import sys,struct
sys.path.insert(0,'tools')
import mlmode_s9 as base
_p06,p06,_p09,p09=base._load_bins()
P06B=0x11C336000
o=0x11CB9F200-P06B
print('u64 view around 0x11CB9F200:')
for i in range(24):
    va=0x11CB9F200+i*8
    v=struct.unpack_from('<Q',p06,va-P06B)[0]
    print('  0x%X  0x%016X'%(va,v))

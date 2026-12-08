
import sys,struct
sys.path.insert(0,'tools')
import mlmode_s9 as base
_p06,p06,_p09,p09=base._load_bins()
P06B=0x11C336000
G=0x11CB9F000
print('struct dump @0x%X'%G)
for off in range(0,0x340,8):
    va=G+off
    v=struct.unpack_from('<Q',p06,va-P06B)[0]
    w=struct.unpack_from('<I',p06,va-P06B)[0]
    print('  +0x%03X  0x%016X  (u32=0x%08X)'%(off,v,w))

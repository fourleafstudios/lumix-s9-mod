
import sys,struct
sys.path.insert(0,'tools')
import mlmode_s9 as base, mlprores as mp
_p06,p06,_p09,p09=base._load_bins()
P06B=0x11C336000
c,p=mp._open_console('COM3')
mp._cmd(c,'',0.4)
L=base.LUT_DRV_BASE
raw=mp._dq_bytes(c,L,96*4)
live=list(struct.unpack('<96I',raw))
print('slot  live      stock     changed')
for i in range(96):
    va=L+i*4
    sv=struct.unpack_from('<I',p06,va-P06B)[0]
    if live[i]!=sv:
        print(' %3d  0x%08X 0x%08X  <== CHANGED'%(i,live[i],sv))
print('--- DESC check ---')
for d,name in ((0x11D55D620,'UHD25'),(0x11D55FB40,'UHD50')):
    q=mp._dq_bytes(c,d,0x10); v=struct.unpack('<4I',q)
    st=struct.unpack_from('<4I',p06,d-P06B)
    print('%s @0x%X live w=%d h=%d f0C=%d | stock w=%d h=%d'%(name,d,v[1],v[2],v[3],st[1],st[2]))

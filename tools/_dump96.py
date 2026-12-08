
import sys,struct
sys.path.insert(0,'tools')
import mlmode_s9 as base
_p06,p06,_p09,p09=base._load_bins()
P06B=0x11C336000; LUT=0x11E3CD960
vals=[struct.unpack_from('<I',p06,LUT-P06B+i*4)[0] for i in range(96)]
for g in range(24):
    chunk=vals[g*4:g*4+4]
    print('grp%2d slots %2d-%2d : '%(g,g*4,g*4+3)+' '.join('0x%02X'%v for v in chunk))

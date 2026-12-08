
import sys,re
sys.path.insert(0,'tools')
import mlmode_s9 as base
_p06,p06,_p09,p09=base._load_bins()
for lo,hi in ((0x59C200,0x59CA00),(0x5B5800,0x5B5C00)):
    print('=== P09 0x%X-0x%X ==='%(lo,hi))
    seg=p09[lo:hi]
    for m in re.finditer(rb'[ -~]{3,}',seg):
        print('  0x%X  %s'%(lo+m.start(), m.group().decode('latin1')))

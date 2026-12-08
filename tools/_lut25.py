
import sys, struct
sys.path.insert(0,'tools')
import mlmode_s9 as base
import mlmode_s9_lowfps_exp as lf
import mlmode_s9_422_exp as x422
LUT=base.LUT_DRV_BASE
_,p06,_,p09 = base._load_bins()
def stock(slot):
    off = LUT + slot*4 - 0x11C336000
    return struct.unpack('<I', p06[off:off+4])[0]
def dump(name, ops):
    print('===', name)
    seen={}
    for op in ops:
        k,va,val = op[0],op[1],op[2]
        if k=='u32' and LUT <= va < LUT+96*4:
            seen[(va-LUT)//4]=val
    for slot in sorted(seen):
        print('  slot %2d -> 0x%02X  (stock 0x%02X)' % (slot, seen[slot], stock(slot)))
    print('  LUT writes:', len(seen))
dump('lowfps 3kog_2880_25p', lf.MODES['3kog_2880_25p']['build'](False))
dump('x422_cs4k_25p', x422.EXPERIMENTAL_MODES['x422_cs4k_25p']['build'](False))
dump('x422_3kog_2880 (50p)', x422.EXPERIMENTAL_MODES['x422_3kog_2880']['build'](False))
dump('base 3kog_2880 (50p VERIFIED)', base.MODES['3kog_2880']['build'](False))
print('--- stock slots ---')
print(' '.join('%d:0x%02X'%(i,stock(i)) for i in range(96)))

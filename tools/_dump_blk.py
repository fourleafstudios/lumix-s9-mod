import sys, struct
sys.path.insert(0,'tools'); sys.path.insert(0,'experimental_hfr_120p_untested/tools')
import mlmode_s9 as base
_, p06, _, p09 = base._load_bins()
off0 = base.P06_BASE
def dump(va, n=24, tag=''):
    print('--- %s 0x%09X' % (tag, va))
    for i in range(n):
        o = va - off0 + i*4
        print('  +0x%02X = 0x%08X' % (i*4, struct.unpack_from('<I', p06, o)[0]))
dump(0x11E3EC2F0, 20, 'drv0x18 100p block')
dump(0x11E3EC368, 20, 'drv0x18 50p block')
# check scratch usage: list which offsets in SCR are non-0xFF
SCR = base.SCR_CTU_BASE
print('--- SCR non-erased words (first 40) ---')
cnt=0
for o in range(0, 0x1000, 4):
    v = struct.unpack_from('<I', p06, SCR - off0 + o)[0]
    if v != 0xFFFFFFFF:
        print('  +0x%03X = 0x%08X' % (o, v)); cnt+=1
        if cnt>40: break

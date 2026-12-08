import sys, struct
from collections import Counter
sys.path.insert(0,'tools'); sys.path.insert(0,'experimental_hfr_120p_untested/tools')
import mlmode_s9 as base
_, p06, _, p09 = base._load_bins()
def u32(o): return struct.unpack_from('<I', p06, o)[0]
ws = Counter()
va=0x11D550000
while va < 0x11D640000:
    o=va-base.P06_BASE
    w=u32(o+0x04)&0xFFFF; h=u32(o+0x08)&0xFFFF
    if 320<=w<=8192 and 240<=h<=4096:
        ws[(w)] += 1
    va += 4
print('stock DESC widths:', sorted(ws.items()))

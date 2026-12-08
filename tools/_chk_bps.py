
import sys
sys.path.insert(0,'tools')
import mlmode_s9_422_exp as X
X._set_bps('x422_3kog_2880')
ops=X.EXPERIMENTAL_MODES['x422_3kog_2880']['build'](False)
bps=[(hex(va),v) for k,va,v,e in ops if isinstance(va,int) and (str(va).endswith('0') ) and v in (200000000,200000)]
# simpler: filter by value
sel=[(hex(va),v) for k,va,v,e in ops if v in (200000000,200000)]
print('bps writes:', len(sel))
for x in sel[:6]: print('  ',x)
print('total ops', len(ops))

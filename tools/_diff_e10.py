import os, sys, struct
ROOT = r'D:/DSH/work/lumix-s9-mod'
sys.path.insert(0, os.path.join(ROOT,'tools'))
sys.path.insert(0, os.path.join(ROOT,'experimental_hfr_120p_untested','tools'))
import mlmode_s9 as base
import mlmode_s9_hfr_exp as exp

_, p06, _, p09 = base._load_bins()

def qm(mod, name):
    info = mod.MODES[name]
    ops = info['build'](False)
    comp = getattr(mod,'_compile_qwords',None) or base._compile_qwords
    qs = comp(ops, p06, p09)
    return {q[0]: q[2] for q in qs}, qs

e10, q10 = qm(exp, 'cs6k_100p_0c')
e7,  q7  = qm(exp, 'cs6k_100p_stock18')
v25, q25 = qm(base, 'cs6k_25p')

print('E10 qwords=%d  E7=%d  cs6k_25p(verified)=%d' % (len(e10), len(e7), len(v25)))

def band(va):
    if 0x11E5B6000 <= va < 0x11E5C0000: return 'scratch'
    if 0x11D550000 <= va < 0x11D640000: return 'desc/tile'
    if 0x11EE00000 <= va < 0x11EF00000: return 'p09-vcl'
    if 0x11C000000 <= va < 0x11E000000: return 'p06-code'
    if 0x11E3C0000 <= va < 0x11E400000: return 'lut/timing'
    return 'other'

# E10 独有的写（cs6k_25p 不写这些地址）且落在 code/vcl 区 -> 新引入的几何改动
novel = [va for va in e10 if va not in v25]
print()
print('E10 writes %d addresses not written by verified cs6k_25p' % len(novel))
from collections import Counter
print(' by band:', Counter(band(v) for v in novel))

# 反查：E10 与 E7 的差异（同为 100p PAL，只差 drv/高度）
print()
print('scratch block words:')
for tag, q in (('E10', e10), ('E7', e7)):
    for va in sorted(q):
        if 0x11E5B6380 <= va < 0x11E5B6400:
            print('  %s 0x%09X = 0x%016X' % (tag, va, q[va]))

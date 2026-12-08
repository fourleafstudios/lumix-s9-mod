import sys, struct
sys.path.insert(0,'tools'); sys.path.insert(0,'experimental_hfr_120p_untested/tools')
import mlmode_s9_hfr_exp as exp, mlmode_s9 as base
print('MODES keys:', len(exp.MODES))
for k in exp.MODES:
    if 'cs6k' in k or '4608' in k: print('  ', k)
# confirm DRV consts
for n in ('DRV_6K_1X3_12B','DRV_6K_1X3_11B'):
    print(n, hex(getattr(base, n, getattr(exp, n, 0))))


import os, sys
ROOT = r'D:/DSH/work/lumix-s9-mod'
sys.path.insert(0, os.path.join(ROOT,'tools'))
sys.path.insert(0, os.path.join(ROOT,'experimental_hfr_120p_untested','tools'))
import mlmode_s9 as base
import mlmode_s9_hfr_exp as exp
try:
    import mlmode_s9_422_exp as x422
except Exception as e:
    x422 = None; print('x422 import fail', e)
try:
    import mlmode_s9_lowfps_exp as low
except Exception as e:
    low = None; print('lowfps import fail', e)

TARGET = 0x11C784408
LIVE = 0xB900002052816800
mods = {'base': base}
if exp: mods['exp'] = exp
if x422: mods['x422'] = x422
if low: mods['low'] = low

for tag, m in mods.items():
    M = getattr(m, 'MODES', None) or getattr(m, 'EXPERIMENTAL_MODES', None) or {}
    for name, info in M.items():
        try:
            ops = info['build'](False)
        except Exception as e:
            continue
        try:
            q = m._compile_qwords(ops)
        except Exception as e:
            continue
        for (kind, va, val) in q:
            if va == TARGET:
                mark = '  <== MATCH LIVE' if val == LIVE else ''
                print('%-6s %-24s %s 0x%016x%s' % (tag, name, kind, val, mark))

import os, sys, json, subprocess
ROOT = r'D:/DSH/work/lumix-s9-mod'
sys.path.insert(0, os.path.join(ROOT,'tools'))
sys.path.insert(0, os.path.join(ROOT,'experimental_hfr_120p_untested','tools'))
import mlmode_s9 as base
import mlmode_s9_hfr_exp as exp
import mlmode_s9_422_exp as x422
import mlmode_s9_lowfps_exp as low

_, p06, _, p09 = base._load_bins()
mods = [('base', base, 'MODES'), ('exp', exp, 'MODES'), ('x422', x422, 'EXPERIMENTAL_MODES'), ('low', low, 'MODES')]

# addr -> set of (mode, patch value)
pmap = {}
for tag, m, attr in mods:
    for name, info in getattr(m, attr).items():
        try:
            ops = info['build'](False)
            comp = getattr(m, '_compile_qwords', None) or base._compile_qwords
            qs = comp(ops, p06, p09)
        except Exception:
            continue
        for qva, stk, pat, scr in qs:
            pmap.setdefault(qva, set()).add((name, pat))

# live values just observed after reboot
LIVE = {
 0x11EE17328: 0x2a0603e85280a005,
 0x11EE17350: 0x2a0603e85280a005,
 0x11EE17440: 0x5280a00552800047,
 0x11EE17458: 0x17ffffbb5282e806,
}
for addr, live in LIVE.items():
    hits = [n for n, p in pmap.get(addr, ()) if p == live]
    print('0x%09X live=0x%016X  matches_our_patch=%s' % (addr, live, hits or 'NONE'))
print()
print('modes writing 0x11EE17328 with any value:')
for n, p in sorted(pmap.get(0x11EE17328, ())):
    print('   %-22s 0x%016X' % (n, p))

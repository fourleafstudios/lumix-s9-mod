import json, sys, os
sys.path.insert(0, os.path.abspath('.'))
import mls9txt, mlmode_s9
mods = {}
for nm, fn in (("S9_0B", mls9txt.build_s0b), ("S9_MENU", mls9txt.build_menu), ("S9_NR0", mls9txt.build_s1)):
    s = fn()
    mods[nm] = {"title": s.title, "lines": s.lines}
for k in sorted(mlmode_s9.MODES):
    s = mls9txt.build_mode(k)
    mods[s.name] = {"title": s.title, "lines": s.lines}
json.dump({"schema": 1, "firmware": "0210", "model": "DC-S9", "cmds_per_sec": mls9txt.CMDS_PER_SEC,
           "write_ranges": [[a,b,n] for a,b,n in mls9txt.WRITE_RANGES],
           "eeprom": [mls9txt.EEPROM_LO, mls9txt.EEPROM_HI],
           "modules": mods}, open('_probe_modules.json','w',encoding='utf-8'), ensure_ascii=False, indent=1)
print("modules", len(mods), "total lines", sum(len(m['lines']) for m in mods.values()))

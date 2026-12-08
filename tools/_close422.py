
import json,io
p='data/verified_modes_manifest.json'
d=json.load(open(p,encoding='utf-8'))
nb=d['verified_negative_boundaries']
def add(**kw):
    if not any(x.get('item')==kw.get('item') for x in nb): nb.append(kw)
add(item='4:2:2 H.264 4K 25p via 4K50p patch surface — x422_4k_25p',
    status='FAIL_NO_EFFECT_ON_MENU_PATH',
    evidence='Live read @COM3: LUT slots 33/34/35/36/85/86/87/88 = 0x0E->0x08 (CHANGED) and UHD25 DESC 0x11D55D620 w=3840 h=2160 = patched value; viewfinder unchanged in 4K 25p. Patch lands in RAM but the 25p sensor-mode index selects a different LUT slot / crop block, so nothing is consumed.',
    root_cause='Per-mode LUT slot is selected at runtime from a mode descriptor; mapping table is not in P06 (whole image references LUT 0x11E3CD960 exactly once, literal 0x11CB9F280, inside the accessor stubs at 0x11CB9F260). Static reasoning cannot pair menu entry -> slot.',
    recovery='restore / 扣电池 5 秒')
add(item='4:2:2 H.264 DCI-4K 4096x2160 @ 50p — x422_c4k_50p',
    status='FAIL_NO_EFFECT_ON_MENU_PATH',
    evidence='205/205 qword written, readback 26/26 OK; on the 4K 50p 4:2:2 menu the viewfinder did not change (C4K 4096 desc family not selectable from that menu entry).',
    root_cause='The 4K50p 4:2:2 menu entry pins the UHD-50 desc family; swapping to the C4K-50 family is not consumed. Only geometry variants that keep the UHD50 family are honoured (see X422_4K_OG_50p PASS).',
    recovery='restore / 扣电池 5 秒')
ct=d.setdefault('closed_tracks',[])
if not any(x.get('track','').startswith('X4') for x in ct):
    ct.append({'track':'X4 · 4:2:2 multi-format expansion (25p / 29.97p / C4K-4096) beyond the single 4K50p 4:2:2 entry',
               'verdict':'CLOSED_NO_FURTHER_422_ENTRIES',
               'reason':'In-camera H.264 10-bit 4:2:2 exists only at 4K 50p. Other frame rates have no 4:2:2 encoder entry, and their menu paths index different sensor-mode LUT slots (proved by x422_4k_25p live-read). Swapping desc family away from UHD-50 is not consumed (x422_c4k_50p unchanged viewfinder).',
               'retained':['X422_4K_OG_50p (3840x2160@50p H.264 10-bit 4:2:2, 3:2 sensor crop squeezed into 16:9)']})
json.dump(d,open(p,'w',encoding='utf-8'),ensure_ascii=False,indent=2)
print('neg boundaries:',len(nb));print('closed tracks:',[x['track'][:24] for x in ct])

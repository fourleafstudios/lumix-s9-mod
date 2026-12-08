import json,time
p='data/verified_modes_manifest.json'
d=json.load(open(p,encoding='utf-8'))
nb=d['verified_negative_boundaries']
def add(item,status,evidence,root,recovery='restore / 扣电池 5 秒'):
    for e in nb:
        if e.get('item')==item:
            e.update(status=status,evidence=evidence,root_cause=root,recovery=recovery); return 'upd'
    nb.append({'item':item,'status':status,'evidence':evidence,'root_cause':root,'recovery':recovery}); return 'add'
print(add('3K 16:9 2880x1600 @ 119.88p — 3k169_120p_stock (E5)',
 'FAIL_CORRUPT_FRAMES',
 '76 qword written/verified; NTSC MOV FHD 119.88p, E-Stab OFF: live view normal, REC start/stop OK, recorded frames are green/red mosaic garbage.',
 'Stock 455x1760 timing is fine but the 119.88p encoder path cannot carry 2880-wide full-height in ONE slice: every verified 119.88p mode on this body is either the half-height HFR driver drv=0x17 (active 3032x1176) or 2-slice.'))
print(add('3K 16:9 2880x1600 @ 119.88p — 3k169_120p_2t (E11)',
 'FAIL_ENCODER_THROUGHPUT_RESET',
 '115 qword written/verified, status PATCHED 115/OTHER 0; 2-col 1440+1440 L5.2 200M: pressing REC immediately rebooted the body (watchdog reset).',
 'Dual-slice does not save it: 2880x1600x119.88 = 552 MP/s on the HFR path with full-height readout trips the same watchdog as E7 (762 MP/s). The 119.88p pipeline on this body tops out at the half-height drv=0x17 window (<=1176 lines).'))
ct=d.setdefault('closed_tracks',[])
names=[c.get('track','') for c in ct]
if not any('NTSC 3K' in n for n in names):
    ct.append({'track':'NTSC 3K >=16:9 @119.88p (2880x1920 / 2880x1600 / 2880x1728)',
      'verdict':'CLOSED_HFR_HEIGHT_LIMIT_1176',
      'detail':'4 timing/geometry variants tested: E2 374x2142 freeze, E3 384x2086 corrupt frames, E5 stock 455x1760 1-col corrupt frames, E11 2-col watchdog reset. Only drv=0x17 half-height (<=1176 active lines) sustains 119.88p.',
      'retained':['S8 (FHD 1920x1080 119.88p)','S9 (3K CS 2880x1152 119.88p)','S10 (3K US 2880x1152 119.88p)'],
      'date':'2026-12-09'})
json.dump(d,open(p,'w',encoding='utf-8'),ensure_ascii=False,indent=2)
print('nb=',len(nb),'closed=',len(ct))

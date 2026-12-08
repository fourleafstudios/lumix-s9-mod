import json
p='data/verified_modes_manifest.json'
d=json.load(open(p,encoding='utf-8'))
nb=d['verified_negative_boundaries']
def add(item,status,evidence,root,recovery='restore / 扣电池 5 秒'):
    for e in nb:
        if e.get('item')==item:
            e.update(status=status,evidence=evidence,root_cause=root,recovery=recovery); return 'updated'
    nb.append({'item':item,'status':status,'evidence':evidence,'root_cause':root,'recovery':recovery}); return 'added'
print(add('3K Open Gate 2880x1920 @ 119.88p — 3kog_120p_h374 (E2)',
 'FAIL_SENSOR_READOUT_FREEZE',
 '83 qword written & verified; NTSC MOV FHD 119.88p menu, E-Stab OFF: live view OK, REC -> picture froze (UI alive). Watchdog reset the body (restore later found 0 qwords to restore, i.e. RAM patch already gone).',
 'Synthesized timing 374x2142/ws60 = 119.83p shrinks H total from the 448 units used by the verified 100p block; 2880-wide full-height readout cannot sustain the 119.88p line rate -> readout stalls.'))
print(add('3K Open Gate 2880x1920 @ 119.88p — 3kog_120p_h384 (E3)',
 'FAIL_CORRUPT_FRAMES',
 '83 qword written & verified; same menu: live view normal, REC start/stop OK, but recorded picture is green/red mosaic garbage (sensor pixel data invalid at encoder input).',
 '384x2086 vmax only 18 lines above the drv=0x09 full-height minimum 2068 while hmax drops to 384; the readout window is nominally legal but pixel data is corrupt. Full-height 1920-line readout at 119.88p exceeds the 96 MHz timing domain (hmax=448 & vmax>=2068 caps at 96e6/(448*2068)=103.6p).'))
json.dump(d,open(p,'w',encoding='utf-8'),ensure_ascii=False,indent=2)
print('n=',len(nb))

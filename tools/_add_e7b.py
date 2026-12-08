p='experimental_hfr_120p_untested/tools/mlmode_s9_hfr_exp.py'
s=open(p,encoding='utf-8').read().replace('\r\n','\n')
anchor='    "cs6k_120p_04": {'
assert anchor in s, 'anchor miss'
new='''    "cs6k_w4608_100p": {
        "title": "[EXP-E7b] 6K-wide 4608x1280 @ 100.00p (drv=0x18 stock PAL 100p 600x1600, 2-col 2304+2304 L6.0, 589.8 MP/s) - E7 throughput control",
        "menu":  "MOV · FHD 100.00p (0x00FB) 10-bit HEVC 4:2:0 150M (PAL; E-Stab OFF; --no-lv; 3.60:1 desqueeze)",
        "build": lambda lv: _build_fhd_hfr_og(
            DRV_6K_1X3_12B, 4608, 1280, None, None, None, lv,
            crop_wh=(5760, 1600), lv_asp=(18, 5), route_xpan=True,
            desc_level=60, desc_bitrate=(192_000_000, 200_000), tile_2col=(2304, 2304),
        ),
    },
'''
s=s.replace(anchor, new+anchor, 1)
open(p,'w',encoding='utf-8',newline='').write(s.replace('\n','\r\n'))
print('added cs6k_w4608_100p')


p='tools/mlmode_s9_422_exp.py'
s=open(p,encoding='utf-8',newline='').read().replace('\r\n','\n')

anchor='''    "x422_3kog_2880": {'''
add='''    # ===== Batch A: 标准几何 4:2:2（编码器尺寸全部落在原生 {3840x2160,4096x2160,1920x1080}）=====
    "x422_4k_25p": {
        "src": "S6_3kog_2880 (encoder dims stock 3840x2160, UHD25 family)",
        "title": "[EXP] 4K Open Gate 3840x2160 25p (from 3:2 crop, anamorphic) -> H.264 10-bit 4:2:2 200M",
        "menu":  "MOV / 4K (3840x2160) 25p 10-bit H.264 4:2:2 200M",
        "build": lambda lv: _u_build_3kog422(3840, 2160, 1920, 1920, lv, descs=UHD4K_25P_422_DESCS),
    },
    "x422_4k_2997p": {
        "src": "S6_3kog_2880 (NTSC 29.97p, UHD25 family)",
        "title": "[EXP] 4K Open Gate 3840x2160 29.97p (NTSC, 3:2 crop anamorphic) -> H.264 10-bit 4:2:2 200M",
        "menu":  "MOV / 4K (3840x2160) 29.97p 10-bit H.264 4:2:2 200M [NTSC]",
        "build": lambda lv: _u_build_3kog422(3840, 2160, 1920, 1920, lv, descs=UHD4K_2997P_422_DESCS),
    },
    "x422_4k_5994p": {
        "src": "S6_3kog_2880 (NTSC 59.94p, UHD50 family)",
        "title": "[EXP] 4K Open Gate 3840x2160 59.94p (NTSC, 3:2 crop anamorphic) -> H.264 10-bit 4:2:2 200M",
        "menu":  "MOV / 4K (3840x2160) 59.94p 10-bit H.264 4:2:2 200M [NTSC]",
        "build": lambda lv: _u_build_3kog422(3840, 2160, 1920, 1920, lv, descs=UHD4K_5994P_422_DESCS),
    },
    "x422_c4k_25p": {
        "src": "S3_cs4k_25p (DCI 4K native 4096x2160)",
        "title": "[EXP] C4K 4096x2160 25p -> H.264 10-bit 4:2:2 150M",
        "menu":  "MOV / C4K (4096x2160) 25p 10-bit H.264 4:2:2 150M",
        "build": lambda lv: _u_build_cs4k422((5952,3348),(5952,3136),2160,2160,1080,(16,9),(256,135),False,lv),
    },
    "x422_c4k_50p": {
        "src": "S4_cs4k_240 (DCI 4K native 4096x2160)",
        "title": "[EXP] C4K 4096x2160 50p -> H.264 10-bit 4:2:2 200M",
        "menu":  "MOV / C4K (4096x2160) 50p 10-bit H.264 4:2:2 200M",
        "build": lambda lv: _u_build_cs4k422((5952,3348),(5952,3136),2160,2160,1080,(16,9),(256,135),True,lv),
    },
    "x422_fhd_100p": {
        "src": "S9_3k_cs_120p (FHD native 1920x1080)",
        "title": "[EXP] FHD 1920x1080 100p -> H.264 10-bit 4:2:2 150M",
        "menu":  "MOV / FHD 100.00p 10-bit H.264 4:2:2 150M",
        "build": lambda lv: _u_build_fhd_hfr422(
            1920, 1080, lv, (3840,2160), (16,9), False, True,
            drv=base.DRV_FHD_HFR_22, timing=None),
    },
    "x422_fhd_120p": {
        "src": "S8_2kog_120p (FHD native 1920x1080)",
        "title": "[EXP] FHD 1920x1080 119.88p -> H.264 10-bit 4:2:2 150M",
        "menu":  "MOV / FHD 119.88p 10-bit H.264 4:2:2 150M [NTSC]",
        "build": lambda lv: _u_build_fhd_hfr422(
            1920, 1080, lv, (3840,2160), (16,9), False, False,
            drv=base.DRV_FHD_HFR_22, timing=None),
    },
''' + anchor
assert anchor in s
s=s.replace(anchor,add,1)
s=s.replace('"x422_3kog_100p": 150,', '"x422_3kog_100p": 150,\n    "x422_4k_25p": 200, "x422_4k_2997p": 200, "x422_4k_5994p": 200,\n    "x422_c4k_25p": 150, "x422_c4k_50p": 200, "x422_fhd_100p": 150, "x422_fhd_120p": 150,',1)
open(p,'w',encoding='utf-8',newline='').write(s.replace('\n','\r\n'))
print('added 7 modes')

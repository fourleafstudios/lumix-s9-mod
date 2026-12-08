
p='tools/audit_422.py'
s=open(p,encoding='utf-8',newline='').read().replace('\r\n','\n')

# 1) dict entries
s=s.replace('''    "x422_24k_og_100p": 100.0, "x422_3kog_100p": 100.0,
}''','''    "x422_24k_og_100p": 100.0, "x422_3kog_100p": 100.0,
    "x422_4k_25p": 25.0, "x422_4k_2997p": 29.97, "x422_4k_5994p": 59.94,
    "x422_4k_og_50p": 50.0,
    "x422_c4k_25p": 25.0, "x422_c4k_50p": 50.0,
    "x422_fhd_100p": 100.0, "x422_fhd_120p": 119.88,
}''',1)
s=s.replace('''    "x422_24k_og_100p": (2400, 1600), "x422_3kog_100p": (2880, 1920),
}''','''    "x422_24k_og_100p": (2400, 1600), "x422_3kog_100p": (2880, 1920),
    "x422_4k_25p": (3840, 2160), "x422_4k_2997p": (3840, 2160), "x422_4k_5994p": (3840, 2160),
    "x422_4k_og_50p": (3840, 2160),
    "x422_c4k_25p": (4096, 2160), "x422_c4k_50p": (4096, 2160),
    "x422_fhd_100p": (1920, 1080), "x422_fhd_120p": (1920, 1080),
}''',1)
s=s.replace('''    "x422_24k_og_100p": (5952, 3968), "x422_3kog_100p": (5952, 3968),
}''','''    "x422_24k_og_100p": (5952, 3968), "x422_3kog_100p": (5952, 3968),
    "x422_4k_25p": (5952, 3968), "x422_4k_2997p": (5952, 3968), "x422_4k_5994p": (5952, 3968),
    "x422_4k_og_50p": (5952, 3968),
    "x422_c4k_25p": (5952, 3348), "x422_c4k_50p": (5952, 3348),
    "x422_fhd_100p": (3840, 2160), "x422_fhd_120p": (3840, 2160),
}''',1)

# 2) strict for c4k too
s=s.replace('strict = k.startswith("x422_cs4k")','strict = k.startswith("x422_cs4k") or k.startswith("x422_c4k")',1)

# 3) A10 rework: half-height drivers only + crop containment
old='''        if drv is None:
            pass
        elif drv not in DRV_ACTIVE:
            warn("A10", "%s drv=0x%02X 有效窗未收录，跳过驱动窗校验" % (k, drv))
        else:
            aw, ah = DRV_ACTIVE[drv]
            if w > aw or h > ah:
                fail("A10", "%s drv=0x%02X 有效窗 %dx%d 装不下输出 %dx%d（垂直越界 %d 行）"
                     % (k, drv, aw, ah, w, h, max(0, h - ah)))'''
new='''        # 半高读出驱动：输出不得超过其物理读出窗（0x17 只有 1176 行，3:2 全高必越界）。
        # 全幅驱动 (0x08/0x09/0x0C) 是 2x2/1x1 抽采样后再上采样，输出可大于读出窗，不做 A10。
        HALF_HEIGHT_DRV = {0x06: (2020, 1352), 0x17: (3032, 1176)}
        if drv is None:
            pass
        elif drv in HALF_HEIGHT_DRV:
            aw, ah = HALF_HEIGHT_DRV[drv]
            if w > aw or h > ah:
                fail("A10", "%s drv=0x%02X 读出窗 %dx%d 装不下输出 %dx%d（垂直越界 %d 行）"
                     % (k, drv, aw, ah, w, h, max(0, h - ah)))
        # 输出不得超过传感器裁切窗（无法凭空造像素）
        if w > cw or h > ch:
            fail("A10", "%s 输出 %dx%d 大于裁切窗 %dx%d" % (k, w, h, cw, ch))'''
assert old in s
s=s.replace(old,new,1)
open(p,'w',encoding='utf-8',newline='').write(s.replace('\n','\r\n'))
print('audit patched')

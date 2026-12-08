
p='tools/mlmode_s9_422_exp.py'
s=open(p,encoding='utf-8',newline='').read().replace('\r\n','\n')

anchor='''    "x422_3kog_2976": {'''
newmode='''    "x422_4k_og_50p": {
        "src": "S6_3kog_2880 (encoder dims kept stock 3840x2160)",
        "title": "[EXP] 4K Open Gate 3840x2160 (from 3:2 crop 5952x3968, anamorphic) 50p -> H.264 10-bit 4:2:2 200M",
        "menu":  "MOV / 4K (3840x2160) 50p 10-bit H.264 4:2:2 200M (探索版，未实测)",
        "build": lambda lv: _u_build_3kog422(3840, 2160, 1920, 1920, lv),
    },
    "x422_3kog_2976": {'''
assert anchor in s
s=s.replace(anchor,newmode,1)
# add bps entry
s=s.replace('"x422_3kog_2880": 200,', '"x422_3kog_2880": 200, "x422_4k_og_50p": 200,',1)
open(p,'w',encoding='utf-8',newline='').write(s.replace('\n','\r\n'))
print('added x422_4k_og_50p')

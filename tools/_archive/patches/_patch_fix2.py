
def rd(p): return open(p,'rb').read().decode('utf-8').replace('\r\n','\n')
def wr(p,s): open(p,'wb').write(s.replace('\n','\r\n').encode('utf-8'))
p='tools/mlmood.py'; s=rd(p)
s=s.replace('_v422 = [k for k in VERIFIED_STAGES if k.startswith("x422")]',
            '_v422 = [k for k in VERIFIED_STAGES if k.lower().startswith("x422")]')
old='''        _chroma = ("只能 10-bit HEVC 4:2:0" if sid.startswith(("S2_", "S3_", "S4_", "S5_", "S6_", "S7_", "S8_", "S9_", "S10_", "S11_", "S12_", "S13_"))
                   else ("仅 4:2:2（ProRes 422/HQ、All-Intra）" if sid.startswith("S0b") else "与采样无关（仅改 ISP）"))'''
new='''        _chroma = ("H.264 10-bit 4:2:2（编码器标准几何）" if sid.lower().startswith("x422")
                   else ("只能 10-bit HEVC 4:2:0" if sid.startswith(("S2_", "S3_", "S4_", "S5_", "S6_", "S7_", "S8_", "S9_", "S10_", "S11_", "S12_", "S13_"))
                   else ("仅 4:2:2（ProRes 422/HQ、All-Intra）" if sid.startswith("S0b") else "与采样无关（仅改 ISP）")))'''
assert old in s; s=s.replace(old,new)
wr(p,s); print('mlmood chroma fixed')

p2='tools/mlmode_s9_422_exp.py'; t=rd(p2)
old2='''            if cur == patch_v:
                pat += 1
            elif cur == stock:'''
new2='''            if cur == patch_v:
                pat += 1
            elif is_scr and stock == 0 and cur == 0xFFFFFFFFFFFFFFFF:
                stk += 1
            elif cur == stock:'''
assert old2 in t; t=t.replace(old2,new2)
wr(p2,t); print('422 status scratch fixed')

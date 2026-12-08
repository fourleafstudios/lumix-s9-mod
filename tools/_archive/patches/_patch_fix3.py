
def rd(p): return open(p,'rb').read().decode('utf-8').replace('\r\n','\n')
def wr(p,s): open(p,'wb').write(s.replace('\n','\r\n').encode('utf-8'))
p2='tools/mlmode_s9_422_exp.py'; t=rd(p2)
old='''            if cur == patch_v:
                pat += 1
            elif is_scr and stock == 0 and cur == 0xFFFFFFFFFFFFFFFF:
                stk += 1
            elif cur == stock:
                stk += 1
            else:'''
new='''            if patch_v == stock:
                if cur == stock:
                    stk += 1
                else:
                    oth += 1
            elif cur == patch_v:
                pat += 1
            elif is_scr and stock == 0 and cur == 0xFFFFFFFFFFFFFFFF:
                stk += 1
            elif cur == stock:
                stk += 1
            else:'''
assert old in t; t=t.replace(old,new); wr(p2,t); print('ok')

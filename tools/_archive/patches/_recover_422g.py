import marshal
p = r'D:/DSH/work/lumix-s9-mod/tools/__pycache__/_422_tables.cpython-314.pyc'
C = marshal.loads(open(p,'rb').read()[16:]).co_consts
print('idx 57..64 (tail of FHD120 run):')
for i in range(52,66): print(' ',i,type(C[i]).__name__, repr(C[i])[:60])
print(); print('subtab max consts 61..64:', C[61], C[62], C[63], C[64])
print('stock subtab 72..75:', C[72], C[73], C[74], C[75])
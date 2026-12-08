import marshal
p = r'D:/DSH/work/lumix-s9-mod/tools/__pycache__/_422_tables.cpython-314.pyc'
C = marshal.loads(open(p,'rb').read()[16:]).co_consts
names=('UHD25','UHD50','C4K25','C4K50','FHD100','FHD120')
idx=[C.index(n) for n in names]
print('DESC_422_SUBA keys are 4 pool addrs:', [hex(x) for x in C[57:61]])
print()
tot=0
for i,nm in enumerate(names):
    end = idx[i+1] if i+1<len(names) else 66
    addrs=[v for v in C[idx[i]+1:end] if isinstance(v,int) and v>0x100000000]
    tot+=len(addrs)
    print(nm, len(addrs), [hex(a) for a in addrs][:2])
print('total desc', tot)
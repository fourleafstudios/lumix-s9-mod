import marshal
p = r'D:/DSH/work/lumix-s9-mod/tools/__pycache__/_422_tables.cpython-314.pyc'
C = marshal.loads(open(p,'rb').read()[16:]).co_consts
names=('UHD25','UHD50','C4K25','C4K50','FHD100','FHD120')
idx=[C.index(n) for n in names]
for i,nm in enumerate(names):
    end = idx[i+1] if i+1<len(names) else 66
    addrs=[v for v in C[idx[i]+1:end] if isinstance(v,int)]
    t=C[66+i]
    print(nm,'run-addrs n=',len(addrs),'| members n=',len(t[2]))
    if nm=='FHD120':
        print('  run:',[hex(a) for a in addrs])
        print('  mem:',[hex(m[0]) for m in t[2]])
        print('  run-only:',[hex(a) for a in addrs if a not in [m[0] for m in t[2]]])
import marshal, json
p = r'D:/DSH/work/lumix-s9-mod/tools/__pycache__/_422_tables.cpython-314.pyc'
code = marshal.loads(open(p,'rb').read()[16:])
C = code.co_consts
names = ('UHD25','UHD50','C4K25','C4K50','FHD100','FHD120')
idx = [C.index(n) for n in names]
print('name idx', idx)
runs = {}
for i, nm in enumerate(names):
    start = idx[i] + 1
    end = idx[i+1] if i+1 < len(names) else 66
    vals = C[start:end]
    addrs = [v for v in vals if isinstance(v, int)]
    runs[nm] = addrs
    print(nm, 'n=', len(addrs))
print()
for i, nm in enumerate(names):
    t = C[66+i]
    members = t[2]
    print(nm, 'tuple w/h', t[0], t[1], 'members', len(members))
    print('   addrs match?', sorted(m[0] for m in members) == sorted(runs[nm]))
    print('   first', [(hex(m[0]), m[1], m[2], m[3], m[4]) for m in members[:3]])
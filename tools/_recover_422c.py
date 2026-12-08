import marshal, json
p = r'D:/DSH/work/lumix-s9-mod/tools/__pycache__/_422_tables.cpython-314.pyc'
code = marshal.loads(open(p,'rb').read()[16:])
C = code.co_consts
print('index 60..65:')
for i in range(58, 66):
    c = C[i]
    print(i, type(c).__name__, (len(c) if hasattr(c,'__len__') else ''), repr(c)[:200])
print()
print('index 40..57 sample:')
for i in range(40, 58):
    c = C[i]
    print(i, type(c).__name__, (len(c) if hasattr(c,'__len__') else ''), repr(c)[:120])
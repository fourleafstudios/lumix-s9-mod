import marshal, json
p = r'D:/DSH/work/lumix-s9-mod/tools/__pycache__/_422_tables.cpython-314.pyc'
code = marshal.loads(open(p,'rb').read()[16:])
C = code.co_consts
print('search str consts:');
for i,c in enumerate(C):
    if isinstance(c,str) and len(c)<40: print(' ', i, repr(c))
print(); print('tuples:');
for i,c in enumerate(C):
    if isinstance(c,tuple): print(' ', i, 'len', len(c), repr(c)[:80])
print(); print('dicts:');
for i,c in enumerate(C):
    if isinstance(c,dict): print(' ', i, 'len', len(c), repr(list(c.items())[:2])[:150])
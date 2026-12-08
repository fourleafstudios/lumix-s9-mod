import marshal
p = r'D:/DSH/work/lumix-s9-mod/tools/__pycache__/_422_tables.cpython-314.pyc'
code = marshal.loads(open(p,'rb').read()[16:])
print('consts count:', len(code.co_consts))
for i, c in enumerate(code.co_consts):
    t = type(c).__name__
    if isinstance(c, tuple):
        print(i, 'tuple', len(c), 'head=', repr(c[:3])[:160])
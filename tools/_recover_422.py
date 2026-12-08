import dis, marshal, importlib.util, sys, io
p = r'D:/DSH/work/lumix-s9-mod/tools/__pycache__/_422_tables.cpython-314.pyc'
data = open(p,'rb').read()
code = marshal.loads(data[16:])
names = [c.co_name for c in code.co_consts if hasattr(c,'co_name')]
print('module consts:', names)
print('total lines:', code.co_firstlineno)
print('names:', code.co_names)
for c in code.co_consts:
    if isinstance(c, tuple) and len(c) > 3:
        print('tuple len', len(c), c[:2])
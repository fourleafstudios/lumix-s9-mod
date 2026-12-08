import io, os
p = 'tools/s9stock.py'
s = open(p, encoding='utf-8').read().replace('\r\n','\n')
old = '''def stock_of(qva, p05):
    try:
        return base._read_stock_qword(base._P06_CACHE[0], base._P06_CACHE[1], qva)
    except Exception:
        pass'''
new = '''def stock_of(qva, p05):
    # The 4 KiB scratch carve-out (SCR_CTU_BASE..+0x1000) reads back as erased
    # 0xFF on a cold boot, not as zero. base._read_stock_qword's "0 baseline" is a
    # compile-time convenience, not a hardware fact, so a plain scan flags every
    # scratch qword as drift. Treat erased 0xFF..FF as the clean state here; a real
    # leftover patch shows up as a non-0xFF value.
    if base.SCR_CTU_BASE <= qva < base.SCR_CTU_BASE + 0x1000:
        return 0xFFFFFFFFFFFFFFFF
    try:
        return base._read_stock_qword(base._P06_CACHE[0], base._P06_CACHE[1], qva)
    except Exception:
        pass'''
assert old in s, 'anchor miss'
s = s.replace(old, new, 1)
open(p,'w',encoding='utf-8',newline='').write(s.replace('\n','\r\n'))
print('patched s9stock scratch baseline')

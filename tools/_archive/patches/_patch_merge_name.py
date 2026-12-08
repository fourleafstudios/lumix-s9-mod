# -*- coding: utf-8 -*-
import io
p='tools/mls9txt.py'
s=io.open(p,encoding='utf-8',newline='').read()
old='    scr = Script("S9_MERGE_%dMODE" % len(keys), "merge: " + "+".join(keys))'
new=('    import hashlib\n'
     '    tag = hashlib.md5((",".join(keys)).encode("utf-8")).hexdigest()[:6].upper()\n'
     '    scr = Script("S9_MERGE_%dMODE_%s" % (len(keys), tag), "merge: " + "+".join(keys))')
assert old in s
s=s.replace(old,new,1)
io.open(p,'w',encoding='utf-8',newline='').write(s)
import py_compile; py_compile.compile(p, doraise=True); print('ok')
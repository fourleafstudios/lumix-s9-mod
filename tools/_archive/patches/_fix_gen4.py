p='tools/gen_experiment_log.py'
s=open(p,encoding='utf-8').read()
old='rc_txt[:220]))    A(\'\')'
new='rc_txt[:220]))' + chr(10) + '    A(\'\')'
assert old in s
s=s.replace(old,new,1)
open(p,'w',encoding='utf-8',newline=chr(10)).write(s)
import py_compile; py_compile.compile(p, doraise=True); print('compiles OK')
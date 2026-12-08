p='tools/gen_experiment_log.py'
s=open(p,encoding='utf-8').read()
old='    modes = load_modes()' + chr(10)
new='    modes = load_modes()' + chr(10) + '    BT = chr(96)' + chr(10)
assert old in s and 'BT = chr(96)' not in s
s=s.replace(old,new,1)
open(p,'w',encoding='utf-8',newline=chr(10)).write(s)
import py_compile; py_compile.compile(p, doraise=True); print('ok')
p='tools/gen_experiment_log.py'
s=open(p,encoding='utf-8').read()
old="        A('| %d | %s | ' + BT + '%s' + BT + ' | %s | %s |' % (i, (e.get('item','')).replace('|','/'),"
new="        A(('| %d | %s | ' + BT + '%s' + BT + ' | %s | %s |') % (i, (e.get('item','')).replace('|','/'),"
assert old in s
s=s.replace(old,new,1)
open(p,'w',encoding='utf-8',newline=chr(10)).write(s)
import py_compile; py_compile.compile(p, doraise=True); print('ok')
# -*- coding: utf-8 -*-
p='tools/gen_experiment_log.py'
s=open(p,encoding='utf-8').read()
BT=chr(96)
i=s.index("        A('| %d | %s |")
j=s.index('\n', s.index('e.get(\'root_cause\'', i))+1
new=[
"        def g(*names):",
"            for n in names:",
"                v = e.get(n)",
"                if v:",
"                    return str(v).replace('|', '/')",
"            return ''",
"        ev_txt = g('evidence', 'finding', 'conclusion', 'note', 'detail')",
"        rc_txt = g('root_cause', 'implication', 'correction', 'reason', 'next', 'paired_finding')",
"        A('| %d | %s | ' + BT + '%s' + BT + ' | %s | %s |' % (i, (e.get('item','')).replace('|','/'),",
"            e.get('status',''), ev_txt[:220], rc_txt[:220]))",
]
s = s[:i] + '\n'.join(new) + s[j:]
open(p,'w',encoding='utf-8',newline=chr(10)).write(s)
print('patched')
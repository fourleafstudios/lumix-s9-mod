# -*- coding: utf-8 -*-
p='tools/gen_experiment_log.py'
s=open(p,encoding='utf-8').read()
i=s.index('    open(OUT')
tail_lines=[
'    NL = chr(10)',
'    body = NL.join(L) + NL',
"    open(OUT, 'w', encoding='utf-8', newline=NL).write(body)",
"    print('WROTE', OUT, len(L), 'lines')",
'',
"if __name__ == '__main__':",
'    main()',
'',
]
s = s[:i] + chr(10).join(tail_lines)
open(p,'w',encoding='utf-8',newline=chr(10)).write(s)
print('patched tail')

import re
s = open('experimental_hfr_120p_untested/tools/mlmode_s9_hfr_exp.py', encoding='utf-8').read().replace('\r\n','\n')
for m in re.finditer(r'add_parser', s):
    i=m.start(); print('=====', i); print(s[i-40:i+420])

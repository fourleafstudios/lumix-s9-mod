import re
s = open('tools/hfr120_exp_suite.py', encoding='utf-8').read().replace('\r\n','\n')
idx = [m.start() for m in re.finditer(r'add_parser', s)]
print('count', len(idx))
for i in idx:
    print('=====', i)
    print(s[i-30:i+520])

import re
s = open('tools/hfr120_exp_suite.py', encoding='utf-8').read().replace('\r\n','\n')
i=s.find('def cmd_proxy'); print(s[i:i+1400])

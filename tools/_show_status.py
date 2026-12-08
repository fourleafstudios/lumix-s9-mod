import re
p='experimental_hfr_120p_untested/tools/mlmode_s9_hfr_exp.py'
s=open(p,encoding='utf-8').read().replace('\r\n','\n')
i=s.find('def cmd_status')
print(s[i:i+1500])

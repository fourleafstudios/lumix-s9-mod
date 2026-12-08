import re
p='experimental_hfr_120p_untested/tools/mlmode_s9_hfr_exp.py'
s=open(p,encoding='utf-8').read().replace('\r\n','\n')
i=s.find("'cs6k_100p_stock18'")
if i<0: i=s.find('"cs6k_100p_stock18"')
print(s[max(0,i-800):i+900])

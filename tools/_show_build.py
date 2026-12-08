import re
p='experimental_hfr_120p_untested/tools/mlmode_s9_hfr_exp.py'
s=open(p,encoding='utf-8').read().replace('\r\n','\n')
# constants block
i=s.find('def _build_fhd_hfr_og')
print('=== build fn ===')
print(s[i:i+2600])

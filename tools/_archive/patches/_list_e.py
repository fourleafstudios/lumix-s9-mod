import sys,json
sys.path.insert(0,'experimental_hfr_120p_untested/tools')
import mlmode_s9_hfr_exp as x
for k in sorted(x.MODES):
    i=x.MODES[k]
    t=i.get('title','')
    print(k,'|',t)

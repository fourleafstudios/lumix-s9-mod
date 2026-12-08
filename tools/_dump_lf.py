
import sys
sys.path.insert(0,'tools')
import mlmode_s9_lowfps_exp as lf
md = getattr(lf,'MODES',None) or getattr(lf,'EXPERIMENTAL_MODES')
for k,v in md.items():
    print(k,'|',v.get('title','')[:70],'|',v.get('menu','')[:50])
print('---')
import mlmode_s9_422_exp as x
md2 = getattr(x,'EXPERIMENTAL_MODES')
for k,v in md2.items():
    print(k, v.get('menu','')[:60])

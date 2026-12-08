
import sys, os, inspect
sys.path.insert(0,'tools')
import mlmode_s9 as base
import mlmode_s9_422_exp as x422
print('--- _build_3kog source ---')
print(inspect.getsource(base._build_3kog)[:900])
print('--- 422 modes ---')
md = getattr(x422,'EXPERIMENTAL_MODES', None) or getattr(x422,'MODES')
for k,v in md.items():
    print(k, '|', v.get('title','')[:58], '|', v.get('menu','')[:38])

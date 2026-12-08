
import json, os, sys
ROOT = r'D:/DSH/work/lumix-s9-mod'
sys.path.insert(0, os.path.join(ROOT, 'tools'))
p = os.path.join(ROOT, 'data', '_422_runs_probe.json')
print('exists', os.path.exists(p))

import json, os
ROOT = r'D:/DSH/work/lumix-s9-mod'
p = os.path.join(ROOT, 'data', 'verified_modes_manifest.json')
d = json.load(open(p, encoding='utf-8'))
key = 'verified_negative_boundaries'
print('existing type:', type(d.get(key)).__name__)
if isinstance(d.get(key), dict):
    print('keys:', list(d[key])[:10])
elif isinstance(d.get(key), list):
    print('len:', len(d[key]))
    print('sample:', json.dumps(d[key][0], ensure_ascii=False)[:200] if d[key] else None)

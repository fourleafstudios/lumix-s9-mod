import json
p='data/verified_modes_manifest.json'
d=json.load(open(p,encoding='utf-8'))
nb=d['verified_negative_boundaries']
print('n=',len(nb))
print(json.dumps(nb[-1],ensure_ascii=False,indent=1)[:900])
print('KEYS', list(nb[-1].keys()))

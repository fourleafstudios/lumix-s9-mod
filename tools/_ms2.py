import json
d=json.load(open('data/verified_modes_manifest.json',encoding='utf-8'))
print('PASS stages:', len(d['verified_pass_stages']))
for s in d['verified_pass_stages']:
    if isinstance(s,dict):
        print(' ', s.get('id') or s.get('stage'), '|', s.get('geometry') or s.get('desc','')[:40], '|', s.get('status'))
    else: print(' ', s)
print('PENDING:', d['pending_verification_stages'])

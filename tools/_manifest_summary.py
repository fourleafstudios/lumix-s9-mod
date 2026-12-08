import json
d=json.load(open('data/verified_modes_manifest.json',encoding='utf-8'))
print('top keys:', list(d.keys()))
vm = d.get('verified_modes') or d.get('modes') or {}
if isinstance(vm, dict):
    for k,v in vm.items():
        st = v.get('status') if isinstance(v,dict) else v
        print(' ', k, '->', st)
elif isinstance(vm, list):
    for v in vm[:20]:
        print(' ', v.get('id') or v.get('mode'), v.get('status'))
print('neg boundaries:', len(d.get('verified_negative_boundaries',[])))
for b in d.get('verified_negative_boundaries',[]):
    print('  -', b['item'][:70], '|', b['status'])

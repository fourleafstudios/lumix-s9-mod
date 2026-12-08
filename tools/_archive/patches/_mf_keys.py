import json
d=json.load(open('data/verified_modes_manifest.json',encoding='utf-8'))
print(list(d.keys()))
ps=d.get('verified_pass_stages') or d.get('verified_stages')
print(type(ps), len(ps))
e=ps[0] if isinstance(ps,list) else list(ps.items())[0]
print(json.dumps(e,ensure_ascii=False)[:700])
print('PENDING', json.dumps(d.get('pending_verification_stages'),ensure_ascii=False)[:500])

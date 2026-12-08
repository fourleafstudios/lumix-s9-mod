
import json
m=json.load(open('D:/DSH/work/lumix-s9-mod/data/verified_modes_manifest.json',encoding='utf-8'))
st=m['verified_pass_stages']
print("count",len(st))
for s in st:
    print("="*20, s['stage_id'], "|", s.get('track'), "|", s.get('status'), "|", s.get('tool'))
    for k,v in s.items():
        if k in ('stage_id','track','status','tool'): continue
        print("   ",k,":",json.dumps(v,ensure_ascii=False)[:900])
print("#### NEGATIVE")
for s in m['verified_negative_boundaries']:
    print(json.dumps(s,ensure_ascii=False)[:800])

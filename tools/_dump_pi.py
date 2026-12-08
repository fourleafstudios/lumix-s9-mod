
import json
p=json.load(open('D:/DSH/work/lumix-s9-mod/data/patch_inventory.json',encoding='utf-8'))
print(json.dumps(p['S8_to_S12_hfr_modes_nolv'],ensure_ascii=False,indent=1)[:6000])
print("#### track_e_key_discoveries")
print(json.dumps(p['track_e_key_discoveries'],ensure_ascii=False,indent=1)[:4000])

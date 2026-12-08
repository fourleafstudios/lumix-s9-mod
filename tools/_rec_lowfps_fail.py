
import json
p='data/verified_modes_manifest.json'
d=json.load(open(p,encoding='utf-8'))
nb=d['verified_negative_boundaries']
item={
 "item": "Low-fps downgrade probe: 3K Open Gate 25p via 50p mode DESC-family swap — 3kog_2880_25p / 2kog_60p_25p / 3kog_2880_29p",
 "status": "FAIL_LUT_SLOT_25P_NOT_MAPPED",
 "date": "2026-12-09",
 "evidence": "装 3kog_2880_25p（--no-lv，LUT 槽 33-36/85-88 0x0E->0x08，DESC 换 UHD4K_24_25_30P_DESCS）后，菜单切 4K 25p：取景窗内圆形物体不变形（保持正圆）。判据：真 3:2 OG 在 16:9 取景窗中必被纵向压扁（圆->椭圆）；圆保持正圆 = 取景为原生 16:9 裁切 = 25p 未走进 2x2 3:2 读出。",
 "conclusion": "「已验证 50p 档只换 DESC 家族即可降 25p」的便宜假设不成立。4K 25p 菜单槽的读出路径与 48/50/60p 不同族，仅改 DESC+同一批 LUT 槽不足。要 25p OG 必须像 100p 档那样单独补 LUT 槽映射 + 裁切 + 时序，等同新建一档，非免费降帧。",
 "scope": "L1 3kog_2880_25p 已实测；L2 2kog_60p_25p / L3 3kog_2880_29p 同族（同 4K 25p 菜单槽 + 同 UHD4K_24_25_30P_DESCS）未重复上机，按同因判死。",
 "recovery": "s9stock fix 或扣电池 5 秒复原（100% RAM-only）。"
}
nb.append(item)
json.dump(d, open(p,'w',encoding='utf-8'), ensure_ascii=False, indent=2)
print('neg boundaries now', len(nb))

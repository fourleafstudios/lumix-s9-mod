import json, io, os
ROOT='.'
# 1) manifest: 记录 Track X3 关闭
p='data/verified_modes_manifest.json'
d=json.load(open(p,encoding='utf-8'))
d.setdefault('closed_tracks', []).append({
  "track": "X3 · 6K Wide (5952-wide) 100p/120p HFR",
  "closed_on": "2026-12-08",
  "verdict": "CLOSED_TWO_AXIS_BLOCKED",
  "reasons": [
    "吞吐轴：5952x1280@100p = 761.9 MP/s > 原厂 6K OG 30p 证明上限 708.5 MP/s → 按 REC 看门狗重启（E7）。120p 更低。",
    "裁切轴：ISP 裁切器只接受固定画布表（docs/14），5952x2512 / 5760x1600 均不在表内 → 按 REC 冻住（E7b，590 MP/s 仍冻，证明非吞吐）。"
  ],
  "salvage_option": "若日后仍要 6K 宽画幅：crop 必须用表内 6000x2560，帧率上限约 92.9fps，实际取 50p/59.94p；100p/120p 无解。",
  "superseded_by": ["S12_3kog_100p (2880x1920@100p 553 MP/s, PASS)", "S9_3k_cs_120p (2880x1152)", "S10_3k_us_120p (2880x960)"]
})
json.dump(d, open(p,'w',encoding='utf-8'), ensure_ascii=False, indent=2)
print('closed_tracks:', len(d['closed_tracks']))

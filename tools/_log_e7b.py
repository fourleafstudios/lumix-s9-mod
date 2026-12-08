import json
p='data/verified_modes_manifest.json'
d=json.load(open(p,encoding='utf-8'))
d.setdefault('verified_negative_boundaries', []).append({
  "item": "6K-wide 4608x1280 @ 100.00p 2-col HEVC (drv=0x18) — cs6k_w4608_100p / E7b",
  "status": "FAIL_CROP_SCALE_PATH_FREEZE",
  "date": "2026-12-08",
  "finding": "REC freezes the picture while the UI stays alive (same signature as E10), i.e. the encoder never receives frames. Load was only 589.8 MP/s, well under the 708 MP/s proven ceiling, so this is NOT a throughput failure - it is the ISP crop/scale path rejecting the 4608-wide / crop 5760x1600 request for drv=0x18. Note the confounder: 4608 is not a native encode width and crop 5760x1600 is far from the 6000x3368 canvas the calc_crop_wh exits (0x11CBE9F20) are hardcoded around.",
  "paired_finding": "Together with E7 (5952x1280@100p, 761.9 MP/s -> watchdog REBOOT), the two failure modes are different: REBOOT at 762 MP/s = encoder overrun; FREEZE at 590 MP/s = crop/scale path invalid. So Track X3 fails on two independent axes, not one.",
  "next": "Offline analysis of calc_crop_wh (0x11CBE9F20) valid-crop windows for drv=0x18 before any further camera attempt. Do not burn more boots on blind geometry guesses.",
  "recovery": "Power cycle (battery out 5 s). RAM-only."
})
json.dump(d, open(p,'w',encoding='utf-8'), ensure_ascii=False, indent=2)
print('boundaries', len(d['verified_negative_boundaries']))

import json, os
p='data/verified_modes_manifest.json'
d=json.load(open(p,encoding='utf-8'))
d.setdefault('verified_negative_boundaries', []).append({
  "item": "6K Wide 5952x1280 @ 100.00p 2-col HEVC (drv=0x18) — cs6k_100p_stock18 / E7",
  "status": "FAIL_ENCODER_THROUGHPUT_RESET",
  "date": "2026-12-08",
  "finding": "Live view OK, but pressing REC hard-resets the camera (watchdog reboot) instead of a soft freeze. Sensor side is stock (drv=0x18, hmax=600/vmax=1600 = exact 100.000p, no timing write). DESC config is all stock-derived and valid: level 6.0, 192M/200M, 2-col tiles 2976+2976 (stock 6K tiles at 0x11D631584 are also 2976+2976, so tile alignment is native). The load is the problem: 5952x1280x100 = 761.9 MP/s, which is 1.075x the highest rate this encoder is proven at in-camera (native 6K OG 5952x3968@30p = 708.5 MP/s) and 1.38x the highest verified patched rate (S12 3kog_100p 2880x1920@100p = 553 MP/s). Over-running the HEVC encoder triggers a driver watchdog reset.",
  "implication": "Track X3 (5952-wide) at >=100p is encoder-throughput blocked, not geometry or timing blocked. 6K-wide 120p (914 MP/s) and 6K-wide 100p (762 MP/s) both exceed the ~708 MP/s proven ceiling. The practical 6K-wide ceiling is <=59.94p.",
  "control_experiment": "cs6k_w4608_100p (E7b): 4608x1280 @ 100.00p, 589.8 MP/s, identical stock 100p timing, only width/tile/crop reduced (2-col 2304+2304, square 1.25x downscale). Records => confirms throughput ceiling around ~600-700 MP/s; also resets => geometry/level fault elsewhere.",
  "recovery": "Power cycle (battery out 5 s). RAM-only, nothing persisted."
})
json.dump(d, open(p,'w',encoding='utf-8'), ensure_ascii=False, indent=2)
print('boundaries now', len(d['verified_negative_boundaries']))

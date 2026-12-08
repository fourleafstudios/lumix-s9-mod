import json, os, io
ROOT = r'D:/DSH/work/lumix-s9-mod'
p = os.path.join(ROOT, 'data', 'verified_modes_manifest.json')
d = json.load(open(p, encoding='utf-8'))
entry = {
  "item": "6K CinemaScope 1x1 (drv=0x0C) @ 100.00p — cs6k_100p_0c",
  "status": "FAIL_SENSOR_READOUT_LIMIT",
  "date": "2026-12-08",
  "finding": "Live view renders correctly and the level indicator keeps moving, but pressing REC freezes the picture immediately. drv=0x0C is the 6104x2402 11-bit 1x1 readout whose stock timing tops out at 47.95-59.94p; the synthesized 384x2500 block asks for 100.000p = 1.67x the proven 1x1 line rate (6064x2360x100 = 1431 MP/s raw vs 858 MP/s at 59.94p). The sensor never delivers frames, so the encoder stalls on init while the UI thread stays alive.",
  "pipeline": "drv=0x0C, pxclk=96000 kHz, hmax=384, vmax=2500, ws5=160, block@0x11E5B6380, row@0x11E3F5920 fps=10000, 2-col 2976+2976, 5952x1792",
  "correction": "The earlier note 'drv=0x0C physical limit ~111p' was wrong; the real 1x1 ceiling is 59.94p. 6K 100p must ride a binned/skipped readout (drv=0x18, cs6k_100p_stock18) instead of 1x1.",
  "recovery": "Power cycle (battery out 5 s). RAM-only, nothing persisted."
}
d.setdefault('verified_negative_boundaries', []).append(entry)
json.dump(d, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
print('appended; boundaries now', len(d['verified_negative_boundaries']))


import json,datetime
p='data/verified_modes_manifest.json'
d=json.load(open(p,encoding='utf-8'))
entry={
 "stage_id":"X422_4K_OG_50p",
 "track":"Track X4: H.264 10-bit 4:2:2 (encoder-standard geometry)",
 "tool":"tools/mlmode_s9_422_exp.py",
 "status":"PASS",
 "summary":"4K Open Gate anamorphic 4:2:2: encoder kept at stock UHD50 geometry 3840x2160, sensor crop 5952x3968 (3:2) squeezed into 16:9. 114 qword install; records cleanly, stops cleanly, file lands on card.",
 "mode_arg":"x422_4k_og_50p",
 "menu":"MOV / 4K 50p / H.264 10-bit 4:2:2 / 200M",
 "evidence_clips":[{"file":"105_PANA/P1057915.MOV","codec":"h264","profile":"High 4:2:2","width":3840,"height":2160,"pix_fmt":"yuv422p10le","avg_frame_rate":"50/1","bit_rate":199507046,"nb_frames":480,"duration":9.6,"sar":"1:1 (ungraded) / 27:32 after -aspect 3:2 remux","dar":"16:9 raw, 3:2 after remux"}],
 "notes":"Display aspect is 16:9 square-pixel because H.264 encoder does not emit pasp for custom crop; lossless remux with -c copy -aspect 3:2 sets SAR 27:32 / DAR 3:2 with zero re-encode. In-camera SAR not yet exposed.",
 "verified_at":datetime.datetime.now().isoformat(timespec='seconds')
}
d['verified_pass_stages'].append(entry)
json.dump(d,open(p,'w',encoding='utf-8'),ensure_ascii=False,indent=2)
print('appended, total pass stages',len(d['verified_pass_stages']))

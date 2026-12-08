
import json
p='data/verified_modes_manifest.json'
d=json.load(open(p,encoding='utf-8'))
d['verified_negative_boundaries'].append({
 "item": "4:2:2 H.264 smoke gate x422_3kog_2880 (2880x1920@50p, H.264 10-bit 4:2:2 200M)",
 "status": "FAIL_REC_STOP_HANG",
 "date": "2026-12-09",
 "evidence": "用户实测：取景与录制画面全部正常（无冻结/绿边/变形），但按停止键无法正常停止录制，需断电。即 4:2:2 数据通路产出正常画面，故障在停录/收尾(EOB/flush)环节。",
 "hypotheses": [
   "DESC 的帧率/码率字段(+0x20/+0x2C)未被 422 补丁写入，仍继承 1920x1080 兄弟记录的库存值(48/60fps, 144M)，与实际 2880x1920@50p/200M 不一致，编码器收尾等待条件不满足。",
   "H.264 level 天花板：2880x1920@50 = 1,080,000 MB/s > Level 5.1 上限 983,040 MB/s，需 L5.2；若机内 H.264 编码器只到 L5.1 则 flush 卡死。"
 ],
 "next": "读卡确认成片是否已 finalize(moov 完整)及其真实 codec/pix_fmt/分辨率/fps；据结果区分「仅停录信号坏」与「编码器整体卡死」。",
 "recovery": "扣电池 5 秒（RAM-only）。"
})
json.dump(d, open(p,'w',encoding='utf-8'), ensure_ascii=False, indent=2)
print('neg boundaries', len(d['verified_negative_boundaries']))

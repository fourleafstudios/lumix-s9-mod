
import json
p='data/verified_modes_manifest.json'
d=json.load(open(p,encoding='utf-8'))
nb=d['verified_negative_boundaries']
for b in nb:
    if b.get('status')=='FAIL_REC_STOP_HANG':
        b['status']='FAIL_REC_STOP_HANG_PERSISTS'
        b['evidence'] += " 复测：已把 DESC +0x2C/+0x30 从库存 600M 改为菜单 200M 后重装(114 qword)，仍无法停止录制 → 排除单一码率过高。"
        b['hypotheses']=[
          "H.264 编码器被喂入其不支持的几何(2880x1920)/配置：本套 422 补丁实际只改几何+指向 H.264 DESC 家族，从未改动色度格式字段，「4:2:2」目前仅是命名，真正变量是 '换 H.264 编码器 + 自定义几何'。",
          "H.264 level 天花板：2880x1920@50 = 1,080,000 MB/s > L5.1 的 983,040，需 L5.2。",
          "该机身原厂可能根本不提供 H.264 10-bit 4:2:2 录制档，编码器核初始化失败 → 收尾永不完成。" ]
        b['next']="停机分析：读原厂菜单矩阵确认 H.264 支持的色度/最高档；若原厂无 4:2:2-H.264，则该 track 应关闭或改走 HEVC 4:2:2。"
json.dump(d, open(p,'w',encoding='utf-8'), ensure_ascii=False, indent=2)
print('updated')

# -*- coding: utf-8 -*-
import re
p='tools/README.md'
s=open(p,encoding='utf-8').read()
if '**14 档功能**' not in s:
    s=s.replace('**13 档功能**','**14 档功能**',1)
anchor='| [`mlmode_s9_422_exp.py`](mlmode_s9_422_exp.py) |'
i=s.find(anchor)
if i>=0 and 's9stock.py' not in s:
    j=s.find(chr(10), i)+1
    rows=[
    '| [`s9stock.py`](s9stock.py) | 现场自检 | 全库补丁地址并成 union 表逐条读回比对：`scan` 报漂移、`fix --yes` 写回并复验，`[CLEAN]` 才允许装机。FW 区必须 0 漂移；4KiB scratch 区内 0xFFFFFFFF 视为擦除基线，固件开机自用位漂移属正常 |',
    '| [`audit_timing.py`](audit_timing.py) | 时序审计 | 装 100p/120p 前静态复核 T1–T6：LUT 五槽同 drv、时序行 (drv,fps×100,ptr) 与菜单一致（120p 绝不能写 10000）、pxclk×1000/(hmax×vmax) 与目标帧率差 ≤0.15、vmax/ws5 必须偶数、drv=0x09 全高 vmax≥2068、时序块 16B 对齐 |',
    '| [`gen_experiment_log.py`](gen_experiment_log.py) | 文档生成 | 从 `data/verified_modes_manifest.json` 生成 `docs/23_实验记录_成功·失败·挂起.md`（成功 / 失败 / 挂起三段 + 二次开发硬约束）。改了 manifest 必须重跑 |',
    ]
    s=s[:j]+chr(10).join(rows)+chr(10)+s[j:]
    open(p,'w',encoding='utf-8',newline=chr(10)).write(s)
    print('tools/README rows added')
else:
    print('skip tools README')
c='CHANGELOG.md'
t=open(c,encoding='utf-8').read()
if '2026-12-09 · 4:2:2' not in t:
    head=[
    '## 2026-12-09 · 4:2:2 首个 PASS 归档 + NTSC 3K 高帧判死 + 三段台账',
    '',
    '- 新增 PASS：`X422_4K_OG_50p`（4K Open Gate 变形宽银幕 H.264 10-bit 4:2:2，3840×2160 @50p，yuv422p10le，199.5 Mbps，证据 P1057915.MOV）→ 能力表 15 档 / 14 真机 PASS。',
    '- NTSC 3K 120p 判死：E2/E3/E5/E11 四档（2880×1920 与 2880×1600 @119.88p，合成/原厂/1-col/2-col）分别冻死、花屏、花屏、看门狗复位；结论 119.88p 高度上限 = 半高驱动 drv=0x17 的 1176 行，写入 closed_tracks。',
    '- 新增工具：mlmode_s9_422_exp.py status（PATCHED/STOCK/OTHER 实读）、tools/gen_experiment_log.py（自动生成文档）。',
    '- 新增文档：docs/23_实验记录_成功·失败·挂起.md（成功 14 档 / 失败 15 条负向边界 + 3 条关闭轨道 / 挂起候选池）+ 二次开发硬约束 5 条。',
    '- 表格同步：data/LUMIX_S9_关键能力总表.xlsx、README.md、tools/README.md、experimental_hfr_120p_untested/README_HFR_120P_UNTESTED.md。',
    '',
    ]
    k=t.find(chr(10))
    t=t[:k+1]+chr(10)+chr(10).join(head)+t[k+1:]
    open(c,'w',encoding='utf-8',newline=chr(10)).write(t)
    print('CHANGELOG prepended')
else:
    print('skip changelog')
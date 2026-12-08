# -*- coding: utf-8 -*-
import re
p='README.md'
s=open(p,encoding='utf-8').read()
s2=re.sub(r'(├── tools/mlmood\.py[^\n]*?)(\d+) 档已验证 PASS', lambda m: m.group(1)+'14 档已验证 PASS', s, count=1)
print('changed' if s2!=s else 'nochange')
open(p,'w',encoding='utf-8',newline=chr(10)).write(s2)

q='experimental_hfr_120p_untested/README_HFR_120P_UNTESTED.md'
t=open(q,encoding='utf-8').read()
BT=chr(96)
block=('\n---\n\n## 2026-12-09 · NTSC 3K 高帧实测结论（全部失败，已归档）\n\n'
'- **E2 ' + BT + '3kog_120p_h374' + BT + '**（2880x1920 @119.83p，374x2142 合成时序）：REC 后画面冻死，看门狗复位 → ' + BT + 'FAIL_SENSOR_READOUT_FREEZE' + BT + '\n'
'- **E3 ' + BT + '3kog_120p_h384' + BT + '**（2880x1920 @119.847p，384x2086）：取景/起停正常，成片绿红马赛克 → ' + BT + 'FAIL_CORRUPT_FRAMES' + BT + '\n'
'- **E5 ' + BT + '3k169_120p_stock' + BT + '**（2880x1600，原厂 455x1760 时序，1-col）：同样绿红马赛克 → ' + BT + 'FAIL_CORRUPT_FRAMES' + BT + '\n'
'- **E11 ' + BT + '3k169_120p_2t' + BT + '**（2880x1600，原厂时序，2-col 1440+1440）：按 REC 机身直接重启 → ' + BT + 'FAIL_ENCODER_THROUGHPUT_RESET' + BT + '\n'
'- **' + BT + '3kog_120p_clk96_b' + BT + '**（385x2080）：未测（跳测），挂起为二次开发候选。\n\n'
'**结论**：本机 119.88p 可支撑的读出高度上限 = 半高 HFR 驱动 ' + BT + 'drv=0x17' + BT + ' 有效窗 3032x1176；2880x1600 / 2880x1920 全高走 119.88p 四种时序/切片组合全灭。'
'可用 120p 仅 ' + BT + 'S8 (1920x1080)' + BT + ' / ' + BT + 'S9 (2880x1152 CS)' + BT + ' / ' + BT + 'S10' + BT + '。\n\n'
'完整三段台账（成功/失败/挂起）见 ' + BT + 'docs/23_实验记录_成功·失败·挂起.md' + BT + '；逐档证据与根因在 ' + BT + 'data/verified_modes_manifest.json' + BT + ' 的 ' + BT + 'verified_negative_boundaries' + BT + ' / ' + BT + 'closed_tracks' + BT + '。\n')
if '2026-12-09 · NTSC 3K' not in t:
    open(q,'w',encoding='utf-8',newline=chr(10)).write(t.rstrip('\n')+'\n'+block)
    print('exp README updated')
else:
    print('exp README already has block')

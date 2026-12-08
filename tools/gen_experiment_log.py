#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 docs/23_实验记录_成功·失败·挂起.md

数据源：data/verified_modes_manifest.json（唯一事实来源）+ 三个实验引擎的 MODES 清单。
用途：把「已 PASS / 已判死 / 待验证」三类结果固化成交付文档，供二次开发参考。
重生成：python -X utf8 tools/gen_experiment_log.py
"""
import json, os, sys, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
MAN = 'data/verified_modes_manifest.json'
OUT = 'docs/23_实验记录_成功·失败·挂起.md'

def load_modes():
    """尽力枚举三个实验引擎的档位（缺固件环境时降级为空）。"""
    out = {}
    try:
        sys.path.insert(0, os.path.join(ROOT, 'tools'))
        sys.path.insert(0, os.path.join(ROOT, 'experimental_hfr_120p_untested', 'tools'))
        for modname, key in (('mlmode_s9', 'base'), ('mlmode_s9_hfr_exp', 'hfr120'),
                             ('mlmode_s9_422_exp', 'x422'), ('mlmode_s9_lowfps_exp', 'lowfps')):
            try:
                m = __import__(modname)
            except Exception as e:
                out[key] = {'__error__': str(e)}
                continue
            modes = getattr(m, 'MODES', None) or getattr(m, 'EXPERIMENTAL_MODES', {})
            out[key] = {k: (v.get('title') or v.get('desc') or '') for k, v in modes.items()}
    finally:
        pass
    return out

def main():
    d = json.load(open(MAN, encoding='utf-8'))
    modes = load_modes()
    BT = chr(96)
    passed = d.get('verified_pass_stages', [])
    pending = d.get('pending_verification_stages', [])
    neg = d.get('verified_negative_boundaries', [])
    closed = d.get('closed_tracks', [])
    verified_ids = {p.get('mode_arg') for p in passed if p.get('mode_arg')}

    L = []
    A = L.append
    A('# 23 · 实验记录：成功 / 失败 / 挂起')
    A('')
    A('> 自动生成，勿手改。数据源：`data/verified_modes_manifest.json`。重生成：`python -X utf8 tools/gen_experiment_log.py`')
    td = d.get('target_device', {}) or {}
    if isinstance(td, dict):
        td_txt = '%s %s' % (td.get('model',''), td.get('firmware_version','') and ('MC' if False else ''))
        td_txt = ('%s / Model %s / FW %s' % (td.get('model',''), td.get('model_code',''), td.get('firmware_version',''))).strip(' /')
    else:
        td_txt = str(td)
    fw = d.get('firmware_fingerprints', {}) or {}
    if isinstance(fw, dict):
        fw_txt = ', '.join('%s=%s' % (k, (v or {}).get('md5','')[:8]) for k, v in fw.items())
    else:
        fw_txt = str(fw)
    A('> 生成时间：%s ｜ 目标机：%s ｜ 固件指纹：%s' % (datetime.datetime.now().strftime('%Y-%m-%d %H:%M'), td_txt, fw_txt))
    A('')
    A('本文件三段的用途不同：**§1 成功** → 可交付、可直接装机；**§2 失败** → 已判死的方向与确切根因，不要再重复踩；**§3 挂起** → 未验证档位，作为二次开发与后续上机的候选池。')
    A('')
    A('---')
    A('')
    A('## §1 已验证成功（%d 档）' % len(passed))
    A('')
    A('| 阶段 ID | 轨道 | 输出能力 | 证据片段 | 状态 |')
    A('| --- | --- | --- | --- | --- |')
    for p in passed:
        ev = p.get('evidence_clips') or []
        if isinstance(ev, list) and ev and isinstance(ev[0], dict):
            e0 = ev[0]
            evs = '%s: %s %sx%s @%s %s Mbps' % (e0.get('file',''), e0.get('codec',''), e0.get('width',''), e0.get('height',''), e0.get('fps',''), e0.get('bitrate_mbps',''))
            if len(ev) > 1:
                evs += ' …(+%d)' % (len(ev)-1)
        else:
            evs = str(ev)[:120]
        A('| `%s` | %s | %s | %s | %s |' % (
            p.get('stage_id',''), (p.get('track','') or '').replace('|','/'),
            (p.get('summary','') or '').replace('|','/')[:110], evs.replace('|','/'), p.get('status','PASS')))
    A('')
    A('## §2 失败归档（%d 条负向边界 + %d 条已关闭轨道）' % (len(neg), len(closed)))
    A('')
    A('### 2.1 负向边界（逐档实测判死）')
    A('')
    A('| # | 档位 | 判定 | 现象/证据 | 根因 |')
    A('| --- | --- | --- | --- | --- |')
    for i, e in enumerate(neg, 1):
        def g(*names):
            for n in names:
                v = e.get(n)
                if v:
                    return str(v).replace('|', '/')
            return ''
        ev_txt = g('evidence', 'finding', 'conclusion', 'note', 'detail')
        rc_txt = g('root_cause', 'implication', 'correction', 'reason', 'next', 'paired_finding')
        A(('| %d | %s | ' + BT + '%s' + BT + ' | %s | %s |') % (i, (e.get('item','')).replace('|','/'),
            e.get('status',''), ev_txt[:220], rc_txt[:220]))
    A('')
    A('### 2.2 已关闭轨道（整条方向判定不可行）')
    A('')
    for c in closed:
        A('**%s** — `%s`' % (c.get('track',''), c.get('verdict','')))
        A('')
        if c.get('detail'):
            A('- 依据：%s' % c['detail'])
        if c.get('retained'):
            A('- 保留可用替代：%s' % ', '.join(c['retained']))
        if c.get('superseded_by'):
            A('- 由以下档位承接：%s' % ', '.join(c['superseded_by']))
        if c.get('date'):
            A('- 日期：%s' % c['date'])
        A('')
    A('## §3 挂起 / 未验证（二次开发候选池）')
    A('')
    A('### 3.1 主线待补测')
    A('')
    if pending:
        A('| 阶段 ID | 轨道 | 输出能力 | 状态 | 备注 |')
        A('| --- | --- | --- | --- | --- |')
        for p in pending:
            A('| `%s` | %s | %s | `%s` | %s |' % (p.get('stage_id',''), (p.get('track','') or '').replace('|','/'),
                (p.get('menu','') or '')[:80], p.get('status',''), (p.get('rationale','') or '').replace('|','/')[:120]))
    else:
        A('（无）')
    A('')
    A('### 3.2 实验引擎未上机档位')
    A('')
    titles = {'base': '基础引擎 mlmode_s9.py', 'hfr120': 'HFR120 实验引擎 (experimental_hfr_120p_untested/tools/mlmode_s9_hfr_exp.py)',
              'x422': 'H.264 4:2:2 实验引擎 (tools/mlmode_s9_422_exp.py)', 'lowfps': '低帧率实验引擎 (tools/mlmode_s9_lowfps_exp.py)'}
    for key in ('hfr120', 'x422', 'lowfps', 'base'):
        mm = modes.get(key) or {}
        if '__error__' in mm:
            A('- **%s**：离线不可用（%s）' % (titles[key], mm['__error__']))
            continue
        untested = {k: v for k, v in mm.items() if k not in verified_ids and not k.startswith('S')}
        if key == 'base':
            continue
        if not untested:
            continue
        A('**%s** — 未测 %d 档' % (titles[key], len(untested)))
        A('')
        for k in sorted(untested):
            A('- `%s` — %s' % (k, untested[k]))
        A('')
    A('---')
    A('')
    A('## 二次开发须知（硬约束，来自实测）')
    A('')
    A('1. **119.88p 高度上限 = 1176 行**：本机 HFR 只能走半高驱动 `drv=0x17`（有效窗 3032×1176）。2880×1600 / 2880×1920 全高走 119.88p 已四种组合全灭（冻 / 花屏 / 看门狗复位）。')
    A('2. **6K 宽 ≥100p 双轴封死**：吞吐 762 MP/s > 708 MP/s 包络 → 重启；裁切窗必须命中 `docs/14` 合法画布表 → 否则冻结。')
    A('3. **H.264 编码器只吃 `3840×2160 / 4096×2160 / 1920×1080`**：非标尺寸（2880×1920）能录不能收尾。4:2:2 唯一成立解 = 保持 UHD50 几何 + 传感器 3:2 裁切压入 16:9（`X422_4K_OG_50p`）。')
    A('4. **补丁 100% 内存态**：任何复位（含看门狗）后补丁自动消失；切 100p↔120p 前必须 restore 或扣电池，否则共用地址（行 `0x11E3F5B70` / scratch `0x11E5B6380`）互相覆盖，出现「菜单 120p 只出 100p」假故障。')
    A('5. **落卡验收统一用** `tools/analysis/hfr_verify.py`：codec / pix_fmt / 分辨率精确 / avg_frame_rate ±0.15 / 唯一帧 ≥98% / ≥5s 正常停录。')
    A('')
    NL = chr(10)
    body = NL.join(L) + NL
    open(OUT, 'w', encoding='utf-8', newline=NL).write(body)
    print('WROTE', OUT, len(L), 'lines')

if __name__ == '__main__':
    main()

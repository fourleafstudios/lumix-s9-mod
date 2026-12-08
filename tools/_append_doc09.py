p='docs/09_HFR120实验测试蓝图.md'
s=open(p,encoding='utf-8').read()
add="\n---\n\n## Track X3 · 6K Wide（5952 宽）— ❌ 已关闭（2026-12-08）\n\n**判定：双轴封死，整条赛道关闭。** 证据见 `data/verified_modes_manifest.json` 的\n`verified_negative_boundaries` 第 6/7 条与 `closed_tracks`。\n\n| 轴 | 证据 | 现象 | 结论 |\n|---|---|---|---|\n| 编码器吞吐 | E7 `cs6k_100p_stock18` 5952×1280@100p = **761.9 MP/s** | 按 REC **看门狗重启** | >原厂 6K OG 30p 证明上限 **708.5 MP/s**，超限即复位 |\n| ISP 裁切画布 | E7b `cs6k_w4608_100p` 4608×1280@100p = **589.8 MP/s**（远低于 708，仍失败） | 按 REC **冻住**（UI 存活） | crop 5760×1600 / 5952×2512 **不在合法画布表**（见 `docs/14_ISP裁切合法画布目录.md`）|\n\n**连带作废**：E8 `cs6k_120p_04`（913.7 MP/s）、E9 `cs46k_120p_2t`（1061 MP/s）——\n像素率更高、crop 同样非表内，不必再上机。\n\n**若日后仍要 6K 宽画幅**：crop 只能用表内 **6000×2560**（2.344:1），输出 5952×1280\n（1.008×2.0 变形解压）；帧率上限 `708e6/(5952×1280) ≈ 92.9fps` → 实际取 50p/59.94p。\n**100p/120p 在此宽度无解。**\n\n**替代主线**：S12 3K Open Gate 100p（2880×1920，553 MP/s，PASS）/ S9 3K 宽银幕 120p /\nS10 3K UltraScope 120p —— 这三条才是能量产的 100/120p 高画质线。\n\n**上机纪律（教训）**：像素率一律先对 708 MP/s（HEVC 4:2:0）与 497 MP/s（H.264 4:2:2）两条包络校验；\ncrop 一律先查 `docs/14` 合法画布表。两条任一不过，不上机。\n"
if 'Track X3 · 6K Wide（5952 宽）— ❌ 已关闭' not in s:
    open(p,'w',encoding='utf-8',newline='').write(s.rstrip()+chr(10)+add)
    print('appended')
else:
    print('already present')

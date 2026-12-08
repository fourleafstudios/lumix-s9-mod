# -*- coding: utf-8 -*-
import io
p='CHANGELOG.md'
s=io.open(p,encoding='utf-8',newline='').read()
crlf='\r\n' in s
t=s.replace('\r\n','\n')
mark='## 2026-12-09 · 4:2:2 首个 PASS 归档 + NTSC 3K 高帧判死 + 三段台账'
add='## 2026-12-09 · X422_4K_OG_50p 上激活器（网页 + 文件）\n\n- `tools/mls9txt.py` `_mode_table()` 纳入 `mlmode_s9_422_exp.EXPERIMENTAL_MODES`，`build_mode("x422_4k_og_50p")` 可直接编译（23 行 / 690B）。\n- `tools/webgen/_emit_payload.py` 新增 `EXTRA_422`（唯一真机 PASS 档）→ `dist_web/payload.js` g2 由 14 档增至 15 档（21 ops），全量 18 个模块仍与 mls9txt 输出逐字节一致。\n- `dist_web/_app.js` MODE_SPEC 增 `x422_4k_og_50p` 行，`index.html` 内联已同步（node --check OK），`dist_s9_web.zip` 同步更新。\n- `archive/sd_activation/dist_txt_card/S9_X422_4K_OG_50P.TXT` 重新生成（690B）。\n\n'
assert mark in t
t=t.replace(mark, add+mark,1)
io.open(p,'w',encoding='utf-8',newline='').write(t.replace('\n','\r\n') if crlf else t)
print('changelog ok')
# -*- coding: utf-8 -*-
import io
def rw(p,fn):
    s=io.open(p,encoding='utf-8',newline='').read()
    crlf='\r\n' in s
    t=s.replace('\r\n','\n')
    t2=fn(t)
    if t2==t: print('NOCHANGE',p); return
    io.open(p,'w',encoding='utf-8',newline='').write(t2.replace('\n','\r\n') if crlf else t2)
    print('PATCHED',p)

def readme_web(t):
    if '多档一并导入' in t: return t
    add=('\n## 多档一并导入（一个帧率一档）\n\n'
         '- 第 3 步新增勾选式多选区，按**原厂档位**分组：同组内的一档只能选一个，否则共用同一菜单槽、后下发的覆盖前面的。\n'
         '- 勾选多档后先做**地址级冲突分析**：显示 原始条数 → 合并后条数、去重条数、预计耗时，并列出「同址不同值」的地址与覆盖链（前 5 条）。\n'
         '- 零冲突时提示「可以同时驻留」；有冲突或同槽占用时按钮改为二次确认（再点一次才下发，明示后者覆盖前者）。\n'
         '- `导出合并 .TXT` 生成 `S9_MULTI_<N>MODE.TXT`，内容为 `eq <va9> <qword>`，可直接走 S9_INJECT 或串口手工核对。\n'
         '- 已知零冲突组合示例：`cs6k_25p + 3kog_100p`；完全等价别名：`3kog_100p + 3kog_100p_exp`（78 条全同值）。\n'
         '- 注意：100p 与 120p 系列共用时序行 `0x11E3F5B70` 与 scratch `0x11E5B6380`，不要同时勾选；切换前先 restore 或扣电池。\n')
    return t.rstrip('\n')+'\n'+add
rw('dist_web/README.md', readme_web)

HEAD='''## 2026-12-09 · 网页激活器新增「多档一并导入（一个帧率一档）」

- 第 3 步多选区：按原厂档位分组的勾选列表（`#multiList`）+ 全选/清空/合并安装/导出合并 .TXT（`#btnMultiAll` / `#btnMultiNone` / `#btnMultiInstall` / `#btnMultiExport`）。
- `_app.js` 新增 `modeAddrMap` / `multiSelected` / `analyzeMulti` / `multiInfoHtml` / `renderMultiList` / `updateMulti`：逐地址合并，报「原始→合并条数、去重数、预计秒数、同址不同值明细、同槽占用组」。
- 冲突>0 或同槽重复时需二次点击「合并安装所选」才下发（明示后者覆盖前者）；零冲突时直接下发并提示可同时驻留。
- 导出功能生成 `S9_MULTI_<N>MODE.TXT`（`eq <va9> <qword>`），复用 `buildLines` 的合并结果。
- `_body.html` / `_style.css` / `index.html` 同步（内联 CSS + 内联脚本 90105B，node --check OK），`dist_s9_web.zip` 重打包。
- `_dom_smoke2.js` 扩到 15 项：S4 改为 15 档，新增 S7 多档列表渲染、S8 等价档零冲突、S9 同址冲突=85、S10 零冲突组合；`node _dom_smoke2.js` → 15 pass / 0 fail。

'''
def chl(t):
    if '多档一并导入（一个帧率一档）' in t: return t
    anchor='## 2026-12-09 · X422_4K_OG_50p 上激活器'
    assert anchor in t
    return t.replace(anchor, HEAD+anchor, 1)
rw('CHANGELOG.md', chl)

def root(t):
    old='WebSerial 注入 ProRes → 原生菜单 + 15 档（含 4:2:2）'
    new='WebSerial 注入 ProRes → 原生菜单 + 15 档（含 4:2:2，可多档一并导入）'
    if old not in t: return t
    return t.replace(old,new,1)
rw('README.md', root)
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

def tools_readme(t):
    if '--merge' in t: return t
    old='`build --lowfps`（低帧 3 档）/ `build --x422`'
    if old not in t:
        return t
    return t.replace(old, '`build --merge k1,k2`（多档合并：按地址去重、后档覆盖前档，输出 `S9_MERGE_<N>MODE_<hash>.TXT` 并打印同址冲突明细）/ `build --lowfps`（低帧 3 档）/ `build --x422`', 1)
rw('tools/README.md', tools_readme)

def web_readme(t):
    if 'build --merge' in t: return t
    old='- 已知零冲突组合示例'
    assert old in t
    add=('- 离线等价命令：`python -X utf8 tools/mls9txt.py build --merge 3kog_100p,cs6k_25p` → 打印「原始→合并/去重」与同址冲突前 5 条，产出 `archive/sd_activation/dist_txt_card/S9_MERGE_<N>MODE_<hash>.TXT`（与网页导出同一套合并语义）。\n'
         '- 已知零冲突组合示例')
    return t.replace(old, add, 1)
rw('dist_web/README.md', web_readme)

def chl(t):
    if 'build --merge' in t: return t
    anchor='- 导出功能生成 `S9_MULTI_<N>MODE.TXT`（`eq <va9> <qword>`），复用 `buildLines` 的合并结果。'
    assert anchor in t
    add=anchor+'\n- 离线等价 CLI：`tools/mls9txt.py build --merge k1,k2`（`merge_modes()`：按地址去重、后档覆盖前档、`hist` 记录覆盖链），输出 `S9_MERGE_<N>MODE_<md5前6位>.TXT` 并打印冲突统计；实测 `3kog_100p+3kog_100p_exp` 150→75 零冲突、`cs6k_25p+3kog_100p` 102 条零冲突、`2kog_60p+3kog_2880` 210→105 且 85 处同址冲突（与网页 S9 断言一致）。'
    return t.replace(anchor, add, 1)
rw('CHANGELOG.md', chl)
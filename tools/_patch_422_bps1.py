
p='tools/mlmode_s9_422_exp.py'
s=open(p,encoding='utf-8',newline='').read().replace('\r\n','\n')

# 1) add _FORCE_BPS + MODE_BPS near top after imports
anchor='EXPAND_SIBLINGS = True'
assert anchor in s, 'anchor1'
if '_FORCE_BPS' not in s:
    s=s.replace(anchor, anchor + '''

# 每个档位目标码率（Mbps）——来自菜单条目。DESC 的 +0x2C(bps)/+0x30(kbps)
# 库存值属 1920x1080 兄弟记录(400M/600M)，对 4:2:2 的 200M/150M 档明显过高，
# 会导致编码器按 600M 灌流、超出 SD 写速 → 停录卡死 / 文件不落盘。
MODE_BPS = {
    "x422_cs4k_25p": 150, "x422_cs4k_240": 200, "x422_cs4k_83": 200,
    "x422_3kog_2880": 200, "x422_3kog_2976": 200, "x422_2kog_60p": 200,
    "x422_2kog_120p": 150, "x422_3k_cs_120p": 150, "x422_24k_og_100p": 150,
    "x422_3kog_100p": 150,
}
_FORCE_BPS = None''',1)

# 2) in _desc422_ops, after the stride block, append bps writes
old='''        if stride is not None:
            out.append(("u32", dva + 0x44, stride, 0))
    return out'''
new='''        if stride is not None:
            out.append(("u32", dva + 0x44, stride, 0))
        if _FORCE_BPS:
            out.append(("u32", dva + 0x2C, int(_FORCE_BPS) * 1000000, None))
            out.append(("u32", dva + 0x30, int(_FORCE_BPS) * 1000, None))
    return out'''
assert old in s, 'anchor2'
s=s.replace(old,new,1)
open(p,'w',encoding='utf-8',newline='').write(s.replace('\n','\r\n'))
print('patched module with _FORCE_BPS')

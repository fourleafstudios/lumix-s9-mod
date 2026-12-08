# -*- coding: utf-8 -*-
import io
p='tools/mls9txt.py'
s=io.open(p,encoding='utf-8',newline='').read()
crlf='\r\n' in s
t=s.replace('\r\n','\n')

impl = '''
def merge_modes(keys: List[str]) -> Tuple[Script, dict]:
    """多档合并（一个帧率一档）：按地址去重、后档覆盖前档，并给出冲突分析。

    返回 (合并脚本, 报表)。报表字段：raw 原始写入条数 / merged 合并后条数 /
    conflicts [(va, [(mode, val), ...])] 仅列「同址出现过不同值」的地址。
    """
    seen: dict = {}
    hist: dict = {}
    order: List[int] = []
    raw = 0
    for key in keys:
        for ln in build_mode(key).lines:
            parts = ln.split()
            if len(parts) != 3 or parts[0] != "eq":
                continue
            va = int(parts[1], 16)
            val = int(parts[2], 16)
            raw += 1
            if va not in seen:
                order.append(va)
                hist[va] = [(key, val)]
            else:
                if hist[va][-1][1] != val:
                    hist[va].append((key, val))
            seen[va] = val
    scr = Script("S9_MERGE_%dMODE" % len(keys), "merge: " + "+".join(keys))
    scr.echo("MERGE-BEGIN")
    for va in order:
        scr.eq(va, seen[va])
    scr.echo("MERGE-END")
    conflicts = [(va, hist[va]) for va in order
                 if len(hist[va]) > 1 and len({v for _k, v in hist[va]}) > 1]
    return scr, {"raw": raw, "merged": len(order), "conflicts": conflicts}


'''
anchor='def build_merged(scripts: List[Script], name: str = "S9AUTO") -> Script:'
assert t.count(anchor)==1
i=t.index(anchor)
# insert impl before build_merged definition
t=t[:i]+impl+t[i:]

branch = '''    if getattr(a, "merge", None):
        keys = [k.strip() for k in a.merge.split(",") if k.strip()]
        if len(keys) < 2:
            print("--merge 需要至少两档，逗号分隔，例如 --merge 3kog_100p,cs6k_25p")
            return 2
        scr, rep = merge_modes(keys)
        path = os.path.join(d, scr.name + ".TXT")
        n = write_script(scr, path)
        print("  %-24s %4d lines  %6d B" % (scr.name + ".TXT", len(scr), n))
        print("  档位: %s" % ", ".join(keys))
        print("  写入: 原始 %d 条 -> 合并 %d 条（去重 %d）"
              % (rep["raw"], rep["merged"], rep["raw"] - rep["merged"]))
        if rep["conflicts"]:
            print("  [!] 同址不同值 %d 处（后档覆盖前档），前 5 条:" % len(rep["conflicts"]))
            for va, chain in rep["conflicts"][:5]:
                print("      0x%09x <- %s" % (va, " -> ".join("%s=0x%016x" % (k, v) for k, v in chain)))
        else:
            print("  [OK] 地址级零冲突：所选档位可同时驻留")
        print("output: %s" % path)
        return 0
'''
anchor2='''    jobs: List[Script] = []
    if a.preset:'''
assert t.count(anchor2)==1
t=t.replace(anchor2, branch+anchor2,1)

argline='''    p.add_argument("--x422", action="store_true",'''
assert t.count(argline)==1
newarg='''    p.add_argument("--merge", default=None,
                   help="多档合并（一个帧率一档）：逗号分隔的 mode 名，输出 S9_MERGE_<N>MODE.TXT 并打印冲突分析")
    p.add_argument("--x422", action="store_true",'''
t=t.replace(argline,newarg,1)

io.open(p,'w',encoding='utf-8',newline='').write(t.replace('\n','\r\n') if crlf else t)
import py_compile; py_compile.compile(p, doraise=True); print('mls9txt patched + compiles')
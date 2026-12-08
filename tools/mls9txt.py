#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""mls9txt.py - DC-S9 (MC8259 FW 0210) script builder (纯构建器，不碰串口)。

这个模块现在只做一件事：把补丁编译成 shell 命令序列。
它不打开串口、不传文件、不触发脚本 —— SD 卡路径已经归档到
archive/sd_activation/，稳定路径是 tools/s9direct.py（批处理）和
web 端第 2/3 步（WebSerial）。

三条路径共享这里的构建器（build_s0b / build_menu / build_s1 / build_mode），
所以补丁字只有一份来源。

历史结论（保留，因为决定了现在的命令格式）
------------------------------------------
相机 'script' 命令是行导向的 **文本解释器**，不是二进制加载器：

    script A:\S9AUTO.BIN
      -> 'S9C1\x04' is invalid command.
      -> '' is invalid command.      (1236 字节 ARM64 blob 被按行拆开，
      -> '@\x0bB...' is invalid command.  每一段都喂进了命令表)

纯文本则正确执行：

    script A:\T.TXT          # echo ... / eq 11e5b4000 0011223344556677 / dq ...
      -> MOOD-TEST-BEGIN
      -> 000000011E5B4000:0011223344556677 FFFFFFFFFFFFFFFF
      -> MOOD-TEST-END
    (真机验证 2026-12-08)

所以整个载荷就是：每个模块一个 .TXT，每行一条 shell 命令。

已验的 shell 事实（DC-S9 FW 0210, HJ Shell v0.02 on MC8259）：
  eq <addr_hex> <qword_hex>    写 8 字节。地址接受 "11e5b4000" 与 "0x11e5b4000"。
                               值必须是 16 个十六进制字符。单条约 151 ms。
  ew <addr_hex> <half_hex>     写 2 字节
  ed <addr_hex> <word_hex>     写 4 字节
  dq / dw / db <addr_hex>      读 8 / 2 / 1 字节
  echo <text>                  打印文本
  wait <timeout_ms>            暂停
  script <path>                执行文本脚本；路径必须带 A:\ 前缀，且用反斜杠
                               （"A:/x" 打不开）
  view <path>                  显示文本文件
  rx [-b] <path>               XMODEM 接收
  sx <path>                    XMODEM 发送

硬约束（实测）：对 **未映射** 地址做 'eq' 会让 RTOS shell 线程崩掉，几秒后
shell 自行重启，脚本剩余所有行全部丢失。所以每条写操作在编译时都要离线
按固件分区图校验范围；坏地址永远不会进到载荷里。

计时：约 151 ms/条 => 280 行菜单表约 42 秒；完整日常包（约 330 行）约 50 秒。

用法
  python -X utf8 tools/mls9txt.py build --preset daily        # S0b + NR0 + menu
  python -X utf8 tools/mls9txt.py build --preset menu         # menu only
  python -X utf8 tools/mls9txt.py build --mode 3kog_2976      # one mode
  python -X utf8 tools/mls9txt.py build --all                 # every module
  python -X utf8 tools/mls9txt.py verify                      # 逐条范围校验
  python -X utf8 tools/mls9txt.py list                        # 模块目录
  python -X utf8 tools/mls9txt.py selftest                    # 离线正确性
"""

from __future__ import annotations

import argparse
import os
import struct
import sys
from typing import Dict, List, Optional, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

# ------------------------------------------------------------------ 固件分区

P05_BASE = 0x10F925E00
P06_BASE = 0x11C336000
P09_BASE = 0x11ECF6000
P05_SIZE = 46923776
P06_SIZE = 36127440
P09_SIZE = 8257536

# 合法可写区间（离线校验用）。任何写地址必须完整落在其一之内。
WRITE_RANGES: List[Tuple[int, int, str]] = [
    (P05_BASE, P05_BASE + P05_SIZE - 1, "P05"),
    (P06_BASE, P06_BASE + P06_SIZE - 1, "P06"),
    (P09_BASE, P09_BASE + P09_SIZE - 1, "P09"),
    (0x11E5AB000, 0x11E5B3FFF, "scratch-status/list/mdpbuf"),
    (0x11E5B4000, 0x11E5B5FFF, "scratch-menu"),
    (0x11E5B6000, 0x11E5BFFFF, "scratch-ctu"),
]

# 严格禁区（EEPROM，永不写）
EEPROM_LO = 0x10F810000
EEPROM_HI = 0x10F9163FF

SCR_MENU = 0x11E5B4000
SCR_MENU_MAX = 0x11E5B5FFF
STOCK_MENU_TABLE_VA = 0x10FA00FB0
STOCK_MENU_COUNT = 142

MENU_PTR_BUILDER_VA = 0x11C44BA70
MENU_PTR_WL_VA = 0x11C93F298

CMDS_PER_SEC = 6.6          # 151 ms/command, measured


# ------------------------------------------------------------------ 校验

class WriteError(ValueError):
    pass


def check_writable(va: int, size: int = 8) -> str:
    """返回所属区间名；越界/禁区抛 WriteError。"""
    if not (EEPROM_LO <= va <= EEPROM_HI) is False:
        raise WriteError("EEPROM 禁区: 0x%09x" % va)
    for lo, hi, name in WRITE_RANGES:
        if lo <= va and va + size - 1 <= hi:
            return name
    raise WriteError("地址 0x%09x (+%d) 不在任何可写区间" % (va, size))


# ------------------------------------------------------------------ 脚本行

def eq_line(va: int, qword: int) -> str:
    check_writable(va, 8)
    return "eq %08x %016x" % (va, qword)


def eq_pair(va: int, lo: int, hi: int) -> str:
    """写一个 64 位值（lo=低32, hi=高32）。"""
    return eq_line(va, ((hi & 0xFFFFFFFF) << 32) | (lo & 0xFFFFFFFF))


def ws_line(va: int, word: int) -> str:
    check_writable(va, 4)
    return "ed %08x %08x" % (va, word & 0xFFFFFFFF)


class Script:
    """一个模块脚本。"""

    def __init__(self, name: str, title: str = ""):
        self.name = name
        self.title = title
        self.lines: List[str] = []

    def echo(self, text: str) -> None:
        self.lines.append("echo " + text)

    def wait(self, ms: int) -> None:
        self.lines.append("wait %d" % ms)

    def raw(self, line: str) -> None:
        self.lines.append(line)

    def eq(self, va: int, qword: int) -> None:
        self.lines.append(eq_line(va, qword))

    def text(self) -> str:
        body = "\r".join(self.lines) + "\r"
        return body.encode("ascii")

    def __len__(self) -> int:
        return len(self.lines)


# ------------------------------------------------------------------ 数据来源

def load_p05() -> bytes:
    import fw_locate as _fwl
    path = str(_fwl.require_partition("p05"))
    with open(path, "rb") as f:
        return f.read()


def menu_table_blob() -> bytes:
    """142 原厂行 + 43 All-I 行 + 0xFFFF 终止符, 16B 对齐。"""
    import mlunlock_s9
    p05 = load_p05()
    off = STOCK_MENU_TABLE_VA - P05_BASE
    buf = bytearray(p05[off: off + STOCK_MENU_COUNT * 12])
    for qid, freq, _label in mlunlock_s9.ALLI_APPEND_ROWS:
        buf += struct.pack("<III", qid, 6, freq)
    buf += struct.pack("<III", 0x0000FFFF, 0, 0)
    if len(buf) % 16:
        buf += b"\x00" * (16 - (len(buf) % 16))
    if SCR_MENU + len(buf) - 1 > SCR_MENU_MAX:
        raise WriteError("菜单表 %dB 超出 scratch 区" % len(buf))
    return bytes(buf)


EXP_TOOLS_DIR = os.path.join(ROOT, "experimental_hfr_120p_untested", "tools")


def _mode_table():
    """mode_key -> (owner_module, mode_info)。

    三处引擎共存：正式 15 档（mlmode_s9）、低帧 3 档（mlmode_s9_lowfps_exp）、
    E1..E10 探针（experimental_hfr_120p_untested/tools/mlmode_s9_hfr_exp.py）。
    编译必须用**拥有该 mode 的模块**，因为 stock 断言表跟着各自引擎走。
    """
    import mlmode_s9
    t = {k: (mlmode_s9, v) for k, v in mlmode_s9.MODES.items()}
    try:
        import mlmode_s9_lowfps_exp as _LF
        t.update({k: (_LF, v) for k, v in _LF.MODES.items()})
    except Exception:
        pass
    try:
        if EXP_TOOLS_DIR not in sys.path:
            sys.path.insert(0, EXP_TOOLS_DIR)
        import mlmode_s9_hfr_exp as _HX
        t.update({k: (_HX, v) for k, v in _HX.MODES.items()})
    except Exception:
        pass
    try:
        import mlmode_s9_422_exp as _X4
        t.update({k: (_X4, v) for k, v in _X4.EXPERIMENTAL_MODES.items()})
    except Exception:
        pass
    return t


def mode_qwords(mode_key: str) -> List[Tuple[int, int, int, bool]]:
    """按 mode 归属引擎编译。

    三个引擎的能力面不同：mlmode_s9 自带 _load_bins/_compile_qwords；
    mlmode_s9_lowfps_exp 只 re-export MODES（依赖 base 的加载器）；
    mlmode_s9_hfr_exp 自带完整两份。所以这里取 owner 的实现，缺失时回落 base，
    保证任何一档都能编译（否则 build --lowfps 会 AttributeError）。
    """
    import mlmode_s9
    owner, mode = _mode_table()[mode_key]
    _load = getattr(owner, "_load_bins", None) or mlmode_s9._load_bins
    _compile = getattr(owner, "_compile_qwords", None) or mlmode_s9._compile_qwords
    _p06_path, p06, _p09_path, p09 = _load()
    ops = mode["build"](lv=False)
    return _compile(ops, p06, p09)


def mode_qwords_422(mode_key: str) -> List[Tuple[int, int, int, bool]]:
    """4:2:2 试验档（mlmode_s9_422_exp.EXPERIMENTAL_MODES）。"""
    import mlmode_s9
    import mlmode_s9_422_exp as x422
    _p06_path, p06, _p09_path, p09 = mlmode_s9._load_bins()
    ops = x422.EXPERIMENTAL_MODES[mode_key]["build"](False)
    return mlmode_s9._compile_qwords(ops, p06, p09)


# ------------------------------------------------------------------ 模块构造

def build_s0b() -> Script:
    """S0b: ProRes 格式槽 + 3 个 gate/表补丁（不含菜单指针切换）。"""
    import mlunlock_s9
    import json
    path = os.path.join(ROOT, "data", "patch_inventory.json")
    with open(path, "r", encoding="utf-8") as f:
        inv = json.load(f)

    scr = Script("S9_0B", "S0b native ProRes/All-I gates")
    scr.echo("S0B-BEGIN")
    skip = {MENU_PTR_BUILDER_VA, MENU_PTR_WL_VA}
    for row in inv["S0b_native_menu"]["fw_qwords"]:
        va = int(row["va"], 16)
        if va in skip:
            continue
        patch = int(row["patch"], 16)
        scr.eq(va, patch)
    scr.echo("S0B-END")
    return scr


def build_menu() -> Script:
    """S0BMENU: scratch 菜单表全文 + 双指针切换。"""
    blob = menu_table_blob()
    scr = Script("S9_MENU", "S0b scratch menu table + pointer flip")
    scr.echo("MENU-BEGIN")
    n = len(blob) // 8
    for i in range(n):
        q = struct.unpack_from("<Q", blob, i * 8)[0]
        scr.eq(SCR_MENU + i * 8, q)
    scr.echo("MENU-TABLE-DONE")
    scr.eq(MENU_PTR_BUILDER_VA, SCR_MENU)
    scr.eq(MENU_PTR_WL_VA, SCR_MENU)
    scr.echo("MENU-END")
    return scr


def build_s1() -> Script:
    """S1: NR0 全档降噪 28 站点。"""
    import mlunlock_s9
    import json
    path = os.path.join(ROOT, "data", "patch_inventory.json")
    with open(path, "r", encoding="utf-8") as f:
        inv = json.load(f)

    scr = Script("S9_NR0", "S1 NR0 full noise reduction (28 sites)")
    scr.echo("NR0-BEGIN")
    seen: Dict[int, Tuple[int, int]] = {}
    for site in inv["S1_nr0_full"]["sites"]:
        va = int(site["va"], 16)
        patch = int(site["patch_u32"], 16)
        seen[va] = patch
    for va in sorted(seen):
        scr.raw(ws_line(va, seen[va]))
    scr.echo("NR0-END")
    return scr


def build_mode(mode_key: str) -> Script:
    qwords = mode_qwords(mode_key)
    scr = Script("S9_" + mode_key.upper(), mode_key)
    scr.echo("MODE-%s-BEGIN" % mode_key.upper())
    for qva, _stock_q, patch_q, _is_scr in qwords:
        if _stock_q == patch_q:
            continue
        scr.eq(qva, patch_q)
    scr.echo("MODE-%s-END" % mode_key.upper())
    return scr


def build_mode_422(mode_key: str) -> Script:
    qwords = mode_qwords_422(mode_key)
    scr = Script("S9_" + mode_key.upper(), mode_key)
    scr.echo("X422-%s-BEGIN" % mode_key.upper())
    for qva, _stock_q, patch_q, _is_scr in qwords:
        if _stock_q == patch_q:
            continue
        scr.eq(qva, patch_q)
    scr.echo("X422-%s-END" % mode_key.upper())
    return scr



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
    import hashlib
    tag = hashlib.md5((",".join(keys)).encode("utf-8")).hexdigest()[:6].upper()
    scr = Script("S9_MERGE_%dMODE_%s" % (len(keys), tag), "merge: " + "+".join(keys))
    scr.echo("MERGE-BEGIN")
    for va in order:
        scr.eq(va, seen[va])
    scr.echo("MERGE-END")
    conflicts = [(va, hist[va]) for va in order
                 if len(hist[va]) > 1 and len({v for _k, v in hist[va]}) > 1]
    return scr, {"raw": raw, "merged": len(order), "conflicts": conflicts}


def build_merged(scripts: List[Script], name: str = "S9AUTO") -> Script:
    """把多个模块合并成单一脚本。

    必须这样做: 真机实测 'script' 嵌套调用是 ASYNC 的 (0.6s 就返回, 子脚本仍在后台跑),
    而 'wait <ms>' 在脚本解释器里被直接跳过 (不成实际延时)。两个模块交错执行时若写同一
    地址区间会静默错乱。合并成一个文件 = 绝对顺序执行 = 无竞态。
    """
    scr = Script(name, "merged: " + "+".join(s.title or s.name for s in scripts))
    scr.echo(name + "-BEGIN")
    for s in scripts:
        scr.lines.extend(s.lines)
    scr.echo(name + "-END")
    return scr


# ------------------------------------------------------------------ CLI

PRESETS = {
    "menu": ["S9_MENU"],
    "daily": ["S9_0B", "S9_NR0", "S9_MENU"],
    "base": ["S9_0B", "S9_NR0", "S9_MENU"],
}
# 顺序有语义：S9_MENU 会切两个菜单指针，指针一旦指向 scratch，相机随时可能重读
# 菜单表，所以整包里「指针切换」必须是最后一个动作 —— S9_MENU 永远排最后。


def write_script(scr: Script, path: str) -> int:
    body = scr.text()
    with open(path, "wb") as f:
        f.write(body)
    return len(body)


def cmd_list(_a) -> int:
    import mlmode_s9
    print("presets:", ", ".join(sorted(PRESETS)))
    print("modes  :", ", ".join(sorted(mlmode_s9.MODES)))
    try:
        import mlmode_s9_lowfps_exp as _LF
        print("lowfps :", ", ".join(sorted(_LF.MODES)), "(探索版·未实测)")
    except Exception:
        pass
    return 0


def cmd_build(a) -> int:
    import mlmode_s9
    d = outdir()
    os.makedirs(d, exist_ok=True)

    if getattr(a, "merge", None):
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
    jobs: List[Script] = []
    if a.preset:
        for nm in PRESETS[a.preset]:
            jobs.append(BUILDERS[nm]())
    if a.mode:
        jobs.append(build_mode(a.mode))
    if getattr(a, "lowfps", False):
        import mlmode_s9_lowfps_exp as _LF
        lf_scripts = [build_mode(k) for k in sorted(_LF.MODES)]
        lf_names = []
        for scr in lf_scripts:
            path = os.path.join(d, scr.name + ".TXT")
            n = write_script(scr, path)
            lf_names.append(scr.name)
            print("  %-22s %4d lines  %6d B" % (scr.name + ".TXT", len(scr), n))
        merged = build_merged(lf_scripts, name="S9LOWFPS")
        path = os.path.join(d, "S9LOWFPS.TXT")
        n = write_script(merged, path)
        print("  %-22s %4d lines  %6d B  <- A:\\S9LOWFPS.TXT (互斥: 每档之间必须 restore)" % ("S9LOWFPS.TXT", len(merged), n))
        print("  lowfps modes: %s" % ", ".join(lf_names))
        if not (a.preset or a.mode or a.all):
            print("output: %s" % d)
            return 0
    if getattr(a, "x422", False):
        import mlmode_s9_422_exp as _X
        x_scripts = [build_mode_422(k) for k in sorted(_X.EXPERIMENTAL_MODES)]
        x_names = []
        for scr in x_scripts:
            path = os.path.join(d, scr.name + ".TXT")
            n = write_script(scr, path)
            x_names.append(scr.name)
            print("  %-22s %4d lines  %6d B" % (scr.name + ".TXT", len(scr), n))
        merged = build_merged(x_scripts, name="S9AUTO_X422")
        path = os.path.join(d, "S9AUTO_X422.TXT")
        n = write_script(merged, path)
        print("  %-22s %4d lines  %6d B  <- [!] 互斥合并，仅供预览；真机请只拷单档 S9_X422_*.TXT"
              % ("S9AUTO_X422.TXT", len(merged), n))
        print("  x422 modes: %s" % ", ".join(x_names))
        if not (a.preset or a.mode or a.all or getattr(a, "lowfps", False)):
            print("output: %s" % d)
            return 0
    if a.all:
        jobs.append(build_s0b())
        jobs.append(build_menu())
        jobs.append(build_s1())
        for key in sorted(mlmode_s9.MODES):
            jobs.append(build_mode(key))
    if not jobs:
        print("nothing to build; use --preset / --mode / --all")
        return 1

    names = []
    total_lines = 0
    for scr in jobs:
        path = os.path.join(d, scr.name + ".TXT")
        n = write_script(scr, path)
        names.append(scr.name)
        total_lines += len(scr)
        print("  %-22s %4d lines  %6d B" % (scr.name + ".TXT", len(scr), n))

    if a.with_autostart:
        auto = build_merged(jobs)
        path = os.path.join(d, "S9AUTO.TXT")
        n = write_script(auto, path)
        print("  %-22s %4d lines  %6d B  <- script A:\\S9AUTO.TXT"
              % ("S9AUTO.TXT", len(auto), n))
        total_lines += len(auto)

    print("\ntotal %d commands, approx %.0f s on device (~%.1f cmd/s)"
          % (total_lines, total_lines / CMDS_PER_SEC, CMDS_PER_SEC))
    print("output: %s" % d)
    return 0


def cmd_verify(_a) -> int:
    d = outdir()
    if not os.path.isdir(d):
        print("no output dir: %s" % d)
        return 1
    bad = 0
    total = 0
    for fn in sorted(os.listdir(d)):
        if not fn.upper().endswith(".TXT"):
            continue
        path = os.path.join(d, fn)
        with open(path, "rb") as f:
            raw = f.read()
        n = 0
        for ln in raw.decode("ascii", "replace").split("\r"):
            ln = ln.strip()
            if not ln:
                continue
            total += 1
            n += 1
            head = ln.split()[0].lower()
            if head in ("eq", "ed", "ew"):
                parts = ln.split()
                if len(parts) < 3:
                    print("  [BAD] %s: %r" % (fn, ln))
                    bad += 1
                    continue
                try:
                    va = int(parts[1], 16)
                except ValueError:
                    print("  [BAD] %s: bad addr %r" % (fn, ln))
                    bad += 1
                    continue
                try:
                    check_writable(va, 8 if head == "eq" else 4)
                except WriteError as e:
                    print("  [BAD] %s: %s" % (fn, e))
                    bad += 1
        print("  %-22s %4d cmds  OK" % (fn, n))
    print("\n%d commands checked, %d BAD" % (total, bad))
    return 0 if bad == 0 else 1


BUILDERS = {
    "S9_0B": build_s0b,
    "S9_MENU": build_menu,
    "S9_NR0": build_s1,
}


# ------------------------------------------------------------------ SD 卡路径（已归档，不对外暴露）

def outdir() -> str:
    return os.path.join(ROOT, "archive", "sd_activation", "dist_txt_card")


def main() -> int:
    ap = argparse.ArgumentParser(description="DC-S9 SD-card TEXT script generator")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("build")
    p.add_argument("--preset", choices=sorted(PRESETS), default=None)
    p.add_argument("--mode", default=None)
    p.add_argument("--all", action="store_true")
    p.add_argument("--lowfps", action="store_true")
    p.add_argument("--merge", default=None,
                   help="多档合并（一个帧率一档）：逗号分隔的 mode 名，输出 S9_MERGE_<N>MODE.TXT 并打印冲突分析")
    p.add_argument("--x422", action="store_true",
                   help="生成 4:2:2 试验档 SD 脚本（S9_X422_*.TXT + 互斥合并 S9AUTO_X422.TXT）")
    p.add_argument("--with-autostart", action="store_true", default=True)
    p.add_argument("--no-autostart", dest="with_autostart", action="store_false")

    sub.add_parser("verify")
    sub.add_parser("list")

    args = ap.parse_args()
    return {"build": cmd_build, "verify": cmd_verify, "list": cmd_list}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())

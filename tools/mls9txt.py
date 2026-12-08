#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""mls9txt.py - DC-S9 (MC8259 FW 0210) SD-card TEXT script payload generator.

REPLACES the S9C1 binary container approach (mls9c1.py) after live device testing
proved the camera's 'script' command is a LINE-ORIENTED TEXT INTERPRETER, not a
binary loader:

    script A:\S9AUTO.BIN
      -> 'S9C1\x04' is invalid command.
      -> '' is invalid command.      (the 1236-byte ARM64 blob was split by lines
      -> '@\x0bB...' is invalid command.   and every chunk sent to the command table)

A plain TEXT file, by contrast, executes correctly:

    script A:\T.TXT          # contents: echo ... / eq 11e5b4000 0011223344556677 / dq ...
      -> MOOD-TEST-BEGIN
      -> 000000011E5B4000:0011223344556677 FFFFFFFFFFFFFFFF
      -> MOOD-TEST-END
    (verified live on hardware 2026-12-08)

So the whole payload becomes: one .TXT per module, each line a shell command.

Verified shell facts (DC-S9 FW 0210, HJ Shell v0.02 on MC8259):
  eq <addr_hex> <qword_hex>    write 8 bytes. addr accepts "11e5b4000" and "0x11e5b4000".
                               16-hex-digit value required. ~151 ms per command.
  ew <addr_hex> <half_hex>     write 2 bytes
  ed <addr_hex> <word_hex>     write 4 bytes
  dq / dw / db <addr_hex>      read 8 / 2 / 1 bytes
  echo <text>                  print text
  wait <timeout_ms>            pause
  script <path>                execute a TEXT script; path MUST carry the A:\ prefix,
                               and uses BACKSLASH separators ("A:/x" -> cannot open)
  view <path>                  display a text file
  rx [-b] <path>               receive via XMODEM
  sx <path>                    send via XMODEM

HARD CONSTRAINT (measured): an 'eq' to an UNMAPPED address crashes the RTOS shell
thread; the shell then reboots itself a few seconds later and every remaining line
of the script is lost.  Every emitted write is therefore range-validated OFFLINE
against the firmware partition map before the file is written; a bad address never
reaches the card.

Timing: ~151 ms/command => a 280-line menu table is ~42 s; the full daily package
(~330 lines) is ~50 s.

Usage
  python -X utf8 tools/mls9txt.py build --preset daily        # S0b + menu + S1
  python -X utf8 tools/mls9txt.py build --preset menu         # menu only
  python -X utf8 tools/mls9txt.py build --mode 3kog_2976      # one mode
  python -X utf8 tools/mls9txt.py build --all                 # every module
  python -X utf8 tools/mls9txt.py verify                      # range-check every .TXT
  python -X utf8 tools/mls9txt.py list                        # show module catalogue
  python -X utf8 tools/mls9txt.py selftest                    # offline correctness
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


def mode_qwords(mode_key: str) -> List[Tuple[int, int, int, bool]]:
    import mlmode_s9
    _p06_path, p06, _p09_path, p09 = mlmode_s9._load_bins()
    mode = mlmode_s9.MODES[mode_key]
    ops = mode["build"](lv=False)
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
    "daily": ["S9_0B", "S9_MENU", "S9_NR0"],
    "base": ["S9_0B", "S9_MENU", "S9_NR0"],
}


def outdir() -> str:
    return os.path.join(ROOT, "dist_txt_card")


def write_script(scr: Script, path: str) -> int:
    body = scr.text()
    with open(path, "wb") as f:
        f.write(body)
    return len(body)


def cmd_list(_a) -> int:
    import mlmode_s9
    print("presets:", ", ".join(sorted(PRESETS)))
    print("modes  :", ", ".join(sorted(mlmode_s9.MODES)))
    return 0


def cmd_build(a) -> int:
    import mlmode_s9
    d = outdir()
    os.makedirs(d, exist_ok=True)

    jobs: List[Script] = []
    if a.preset:
        for nm in PRESETS[a.preset]:
            jobs.append(BUILDERS[nm]())
    if a.mode:
        jobs.append(build_mode(a.mode))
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
        print("  %-22s %4d lines  %6d B  <- script A:\\S9AUTO.TXT" % ("S9AUTO.TXT", len(auto), n))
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


# ------------------------------------------------------------------ 上卡与执行

def _console(port=None):
    import mlprores as mp
    return mp._open_console(port)


def cmd_push(a) -> int:
    """把 dist_txt_card 里的脚本经 XMODEM 传到相机 SD 卡 (A 盘根目录)。

    XMODEM 契约: getc 必须返回 bytes 或 None, 超时约 150 ms;
    mlconsole.Console.read(timeout, idle) 的 idle 要压到 0.02 才不会提前截断握手字节。
    """
    import io
    import time
    try:
        from xmodem import XMODEM
    except ImportError:
        print("需要 xmodem: pip install xmodem")
        return 1

    d = outdir()
    names = a.files or ["S9AUTO.TXT"]
    c, port = _console(a.port)

    def getc(size, timeout=1):
        end = time.time() + timeout
        while time.time() < end:
            chunk = c.read(0.15, 0.02)
            if chunk:
                return chunk[:size]
        return None

    def putc(data, timeout=1):
        c.write(bytes(data))
        return len(data)

    rc = 0
    try:
        mp_cmd = __import__("mlprores", fromlist=["_cmd"])._cmd
        mp_cmd(c, "", 0.5)
        for fn in names:
            path = os.path.join(d, fn)
            if not os.path.isfile(path):
                print("  [MISS] %s" % fn)
                rc = 1
                continue
            with open(path, "rb") as f:
                payload = f.read()
            c.write("rx A:\\" + fn + "\r")
            time.sleep(0.8)
            c.read(1.0, 0.2)
            ok = XMODEM(getc, putc).send(io.BytesIO(payload), retry=25)
            print("  %-18s %6d B -> %s" % (fn, len(payload), "OK" if ok else "FAIL"))
            if not ok:
                rc = 1
            time.sleep(0.6)
            c.read(0.8, 0.2)
    finally:
        c.close()
    return rc


def cmd_run(a) -> int:
    """触发卡上的脚本并等待写入落地。

    实测: 'script' 立即返回 (0.4s), 真实写入在后台继续; 因此这里触发后
    必须静置 a.wait 秒再核对, 不能以 shell 回提示符为完成标志。
    """
    import time
    import mlprores as mp
    c, port = _console(a.port)
    try:
        mp._cmd(c, "", 0.5)
        c.write("script A:\\" + a.file + "\r")
        t0 = time.time()
        buf = bytearray()
        while time.time() - t0 < 8:
            d = c.read(0.4, 0.1)
            if d:
                buf += d
                if a.file.split(".")[0].upper() in buf.decode("utf-8", "replace") and "-END" in buf.decode("utf-8", "replace"):
                    break
        print("triggered %s (shell returned in %.1fs)" % (a.file, time.time() - t0))
        print("waiting %ds for background writes..." % a.wait)
        time.sleep(a.wait)
    finally:
        c.close()

    if a.check:
        import mlunlock_s9
        return mlunlock_s9.cmd_status(a.port)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="DC-S9 SD-card TEXT script generator")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("build")
    p.add_argument("--preset", choices=sorted(PRESETS), default=None)
    p.add_argument("--mode", default=None)
    p.add_argument("--all", action="store_true")
    p.add_argument("--with-autostart", action="store_true", default=True)
    p.add_argument("--no-autostart", dest="with_autostart", action="store_false")

    sub.add_parser("verify")
    sub.add_parser("list")

    q = sub.add_parser("push")
    q.add_argument("--port", default=None)
    q.add_argument("--files", nargs="*", default=None)

    r = sub.add_parser("run")
    r.add_argument("--port", default=None)
    r.add_argument("--file", default="S9AUTO.TXT")
    r.add_argument("--wait", type=int, default=75)
    r.add_argument("--check", action="store_true", default=True)
    r.add_argument("--no-check", dest="check", action="store_false")

    args = ap.parse_args()
    return {"build": cmd_build, "verify": cmd_verify, "list": cmd_list,
            "push": cmd_push, "run": cmd_run}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())

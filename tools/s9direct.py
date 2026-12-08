#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""s9direct.py - DC-S9 (MC8259 FW 0210) 直连注入器 —— 稳定路径的唯一入口。

把补丁经串口 shell 逐条 eq / ed 下发。全程不碰 SD 卡，不依赖相机的
'script' 命令，也不依赖 XMODEM 传输。

为什么需要这条路径
------------------
旧路径（tools/mls9txt.py 的 push / run）依赖相机的行导向 script 解释器：
脚本文件要先经 XMODEM 落到 A: 根目录，再由人触发一次。实测该通路在部分
卡型/批次上不稳定 —— 写入中途静默丢失、END 标记不回显、shell 线程被某条
地址写崩，多用户反馈无法使用。

直连注入把每一条写命令直接送进 shell，每条都等回显确认，全部发完后整段
回读比对。失败立刻可见、可定位到具体地址，不依赖卡、不依赖 script 解释器。

web 端第 3 步走的是同一条通路（WebSerial 逐行写 shell），本工具是它在
Python 侧的等价实现，两者共享 tools/mls9txt.py 的同一套构建器，所以补丁字
永远只有一份来源。

用法
----
    python -X utf8 tools/s9direct.py list
    python -X utf8 tools/s9direct.py selftest

    python -X utf8 tools/s9direct.py install --pack daily    [--port COM3] [--dry-run]
    python -X utf8 tools/s9direct.py install --pack menu     [--port COM3]
    python -X utf8 tools/s9direct.py install --pack nr0      [--port COM3]
    python -X utf8 tools/s9direct.py install --pack gates    [--port COM3]
    python -X utf8 tools/s9direct.py mode 3kog_2976          [--port COM3] [--dry-run]

    python -X utf8 tools/s9direct.py status                  [--port COM3]
    python -X utf8 tools/s9direct.py restore --feature all   [--port COM3]
"""

from __future__ import annotations

import argparse
import os
import struct
import sys
import time
from typing import Dict, List, Optional, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import mlprores as mp       # noqa: E402
import mls9txt              # noqa: E402

# ------------------------------------------------------------------ 常量

CMDS_PER_SEC = mls9txt.CMDS_PER_SEC      # 6.6 条/秒，真机实测
WRITE_WAIT = 0.50                        # 单条写等回显的上限
READ_WAIT = 0.60                         # 单次 dq 等回显的上限
RECONNECT_TRIES = 6

# 包 = 按顺序执行的模块名列表。顺序有语义：
#   S9_0B   先落 gate 与格式槽（不含菜单指针切换）
#   S9_NR0  再落 28 个降噪/锐化站点（纯代码段，与菜单无关）
#   S9_MENU 最后落 scratch 菜单表全文 + 切两个指针
# 把 S9_MENU 放最后是有意的：指针一旦切到 scratch，相机随时可能重读菜单表，
# 此刻整包必须已经全部落完。这样「指针切换」是整包里最后一个动作，
# 也是 mlunlock_s9.build_plan 注释里承诺的不变量（install 时指针最后切）。
PACKS: Dict[str, List[str]] = {
    "gates": ["S9_0B"],
    "menu":  ["S9_MENU"],
    "nr0":   ["S9_NR0"],
    "daily": ["S9_0B", "S9_NR0", "S9_MENU"],
}

PACK_LABEL = {
    "gates": "ProRes / All-Intra 门槛 + 格式槽",
    "menu":  "菜单表（ProRes / All-Intra 菜单项）",
    "nr0":   "0 降噪 + 0 锐化（28 站点）",
    "daily": "日常包（ProRes + All-Intra + 0 降噪）",
}


# ------------------------------------------------------------------ 计划

class Op:
    """一条写操作。size 只可能是 8（eq）或 4（ed）/ 2（ew）。"""

    __slots__ = ("va", "size", "value", "line")

    def __init__(self, va: int, size: int, value: int, line: str) -> None:
        self.va = va
        self.size = size
        self.value = value
        self.line = line

    def __repr__(self) -> str:                        # pragma: no cover
        return "Op(0x%09x, %d, 0x%x)" % (self.va, self.size, self.value)


def parse_ops(lines: List[str]) -> List[Op]:
    """从 Script.lines 里抽出所有写操作，顺序保留（顺序即语义）。"""
    out: List[Op] = []
    for ln in lines:
        p = ln.split()
        if len(p) != 3:
            continue
        cmd = p[0].lower()
        try:
            va = int(p[1], 16)
            val = int(p[2], 16)
        except ValueError:
            continue
        if cmd == "eq":
            out.append(Op(va, 8, val, ln))
        elif cmd == "ed":
            out.append(Op(va, 4, val, ln))
        elif cmd == "ew":
            out.append(Op(va, 2, val, ln))
    return out


def build_pack(pack: str) -> Tuple[List[str], List[Op]]:
    if pack not in PACKS:
        raise SystemExit("未知包 %r，可选：%s" % (pack, ", ".join(sorted(PACKS))))
    lines: List[str] = []
    for name in PACKS[pack]:
        lines.extend(mls9txt.BUILDERS[name]().lines)
    return lines, parse_ops(lines)


def build_mode(key: str) -> Tuple[List[str], List[Op]]:
    scr = mls9txt.build_mode(key)
    return scr.lines, parse_ops(scr.lines)


def validate(ops: List[Op]) -> None:
    """离线硬护栏：EEPROM 禁区 / 可写区间 / 对齐。任何一条不合规直接抛错。"""
    for op in ops:
        if mls9txt.EEPROM_LO <= op.va <= mls9txt.EEPROM_HI:
            raise SystemExit("EEPROM 禁区写入 0x%09x (%s)" % (op.va, op.line))
        mls9txt.check_writable(op.va, op.size)     # 越界抛 WriteError
        if op.size == 8 and (op.va & 7):
            raise SystemExit("8 字节写未 8B 对齐 0x%09x (%s)" % (op.va, op.line))
        if op.size == 4 and (op.va & 3):
            raise SystemExit("4 字节写未 4B 对齐 0x%09x (%s)" % (op.va, op.line))


def expected_qwords(ops: List[Op]) -> Dict[int, Tuple[int, int]]:
    """把写操作合并成 (8B 对齐地址 -> (期望 qword, 有效位掩码))。"""
    exp: Dict[int, Tuple[int, int]] = {}
    for op in ops:
        qva = op.va & ~7
        want, mask = exp.get(qva, (0, 0))
        if op.size == 8:
            want = op.value & 0xFFFFFFFFFFFFFFFF
            mask = 0xFFFFFFFFFFFFFFFF
        else:
            hi = 1 if (op.va & 4) else 0
            m = ((1 << (op.size * 8)) - 1) << (32 * hi if op.size == 4 else 0)
            want = (want & ~m) | ((op.value << (32 * hi if op.size == 4 else 0)) & m)
            mask |= m
        exp[qva] = (want, mask)
    return exp


# ------------------------------------------------------------------ 传输

def _open(port: Optional[str]):
    c, p = mp._open_console(port)
    return c, p


def _check_camera(c, port: str) -> None:
    mp._cmd(c, "", 0.4)
    ver = mp._cmd(c, "version", 0.8)
    if "DC-S9" not in ver or "0210" not in ver:
        raise SystemExit(
            "相机身份校验失败（%s）：返回 %r\n"
            "  需要 DC-S9 + FW 0210 的服务模式串口。" % (port, ver))


def _send(c, line: str) -> bytes:
    """写一条 shell 命令并等回显/提示符。天然节流到 shell 的处理速率。"""
    c.write(line + "\r")
    t0 = time.time()
    out = b""
    while time.time() - t0 < WRITE_WAIT:
        ch = c.read(timeout=0.12, idle=0.04)
        if not ch:
            break
        out += ch
        if out.rstrip().endswith(b">"):
            break
    return out


def _reopen(cur_c, port: Optional[str]):
    try:
        cur_c.close()
    except Exception:
        pass
    time.sleep(1.2)
    c, p = _open(port)
    _check_camera(c, p)
    return c


def _push_ops(c, ops: List[Op], port: Optional[str], prog) -> Tuple[object, int]:
    """逐条下发，链路掉线自动重连重试。

    返回 (当前串口句柄, 实际发出的条数)。句柄必须回传：重连会换掉底层对象，
    调用方拿旧句柄去做回读会读到空气。
    """
    sent = 0
    total = len(ops)
    for i, op in enumerate(ops, 1):
        last: Optional[BaseException] = None
        for attempt in range(RECONNECT_TRIES):
            try:
                _send(c, op.line)
                last = None
                break
            except Exception as e:                      # 串口层异常种类随驱动而变
                last = e
                prog("  [WARN] 链路掉线 @0x%09x (%s)；重连 %d/%d"
                     % (op.va, e, attempt + 1, RECONNECT_TRIES))
                try:
                    c = _reopen(c, port)
                except Exception as e2:
                    prog("  [WARN] 重连失败：%s" % e2)
                    time.sleep(1.5)
        if last is not None:
            raise SystemExit("写入失败 @0x%09x 重试 %d 次仍不通：%s"
                             % (op.va, RECONNECT_TRIES, last))
        sent += 1
        if i % 40 == 0 or i == total:
            prog("  进度 %d/%d" % (i, total))
    return c, sent


def _verify(c, ops: List[Op], prog) -> Tuple[object, List[Tuple[int, int, int, int]]]:
    """整段回读比对。返回 (串口句柄, 不符项列表)，不符项为 (qva, got, want, mask)。"""
    exp = expected_qwords(ops)
    addrs = sorted(exp)
    # 合并连续 qword 成区间，减少 dq 往返
    runs: List[Tuple[int, int]] = []
    for qva in addrs:
        if runs and qva == runs[-1][1] + 8:
            runs[-1] = (runs[-1][0], qva)
        else:
            runs.append((qva, qva))

    bad: List[Tuple[int, int, int, int]] = []
    done = 0
    for lo, hi in runs:
        n = hi - lo + 8
        raw = None
        last: Optional[BaseException] = None
        for attempt in range(RECONNECT_TRIES):
            try:
                raw = mp._dq_bytes(c, lo, n)
                last = None
                break
            except Exception as e:                      # 读失败可能是掉线，也可能是 shell 忙
                last = e
                prog("  [WARN] 回读 @0x%09x 失败 (%s)；重连重试 %d/%d"
                     % (lo, e, attempt + 1, RECONNECT_TRIES))
                try:
                    c = _reopen(c, None)
                except Exception as e2:
                    prog("  [WARN] 重连失败：%s" % e2)
                    time.sleep(1.5)
        if last is not None or raw is None:
            raise SystemExit("回读失败 @0x%09x (+%d) 重试 %d 次仍不通：%s"
                             % (lo, n, RECONNECT_TRIES, last))
        for off in range(0, n, 8):
            qva = lo + off
            if qva not in exp:
                continue
            want, mask = exp[qva]
            got = struct.unpack_from("<Q", raw, off)[0]
            if (got & mask) != (want & mask):
                bad.append((qva, got, want, mask))
        done += len(range(lo, hi + 1, 8))
        prog("  回读 %d/%d" % (min(done, len(addrs)), len(addrs)))
    return c, bad


# ------------------------------------------------------------------ 命令

def cmd_list(_a) -> int:
    print("包（--pack）：")
    for k in ("daily", "menu", "nr0", "gates"):
        lines, ops = build_pack(k)
        print("  %-6s %-38s %3d 行 / %3d 条写  约 %.0f 秒"
              % (k, PACK_LABEL[k], len(lines), len(ops), len(ops) / CMDS_PER_SEC))
    import mlmode_s9
    print("\n单档模式（mode <key>）：")
    print("  " + ", ".join(sorted(mlmode_s9.MODES)))
    print("\nSD 卡路径已归档，不在本工具内。见 archive/sd_activation/README.md")
    return 0


def cmd_selftest(_a) -> int:
    ok = 0
    fail = 0

    def chk(cond: bool, msg: str) -> None:
        nonlocal ok, fail
        if cond:
            ok += 1
        else:
            fail += 1
            print("  [FAIL] %s" % msg)

    # 1) 每个包都能构建、都过硬护栏
    counts = {}
    for k in ("gates", "menu", "nr0", "daily"):
        lines, ops = build_pack(k)
        counts[k] = len(ops)
        try:
            validate(ops)
            chk(True, "")
        except SystemExit as e:
            chk(False, "包 %s 校验失败：%s" % (k, e))
        chk(len(ops) > 0, "包 %s 没有写操作" % k)
        chk(any(ln.startswith("echo ") for ln in lines), "包 %s 缺 echo 标记" % k)

    # 2) 条数必须与 web 端载荷一致（同一套构建器，只是序列化方式不同）
    chk(counts["gates"] == 6, "gates 应为 6 条（8 个 fw qword 减 2 个指针），实为 %d" % counts["gates"])
    chk(counts["menu"] == 282, "menu 应为 282 条（280 qword + 2 指针），实为 %d" % counts["menu"])
    chk(counts["nr0"] == 28, "nr0 应为 28 条，实为 %d" % counts["nr0"])
    chk(counts["daily"] == 316, "daily 应为 316 条，实为 %d" % counts["daily"])
    chk(counts["daily"] == counts["gates"] + counts["menu"] + counts["nr0"],
        "daily 应等于三包之和")

    # 3) 顺序语义：daily 里 S9_MENU 的两个指针必须是最后两条
    _, dops = build_pack("daily")
    ptr_addrs = {mls9txt.MENU_PTR_BUILDER_VA, mls9txt.MENU_PTR_WL_VA}
    tail = {op.va for op in dops[-2:]}
    chk(tail == ptr_addrs, "daily 末两条应为菜单双指针，实为 %s" % [hex(v) for v in tail])

    # 4) 所有 8B 写都对齐；所有写都在可写区间
    _, dops = build_pack("daily")
    chk(all(not (op.size == 8 and op.va & 7) for op in dops), "存在未对齐的 8B 写")
    chk(all(op.va < mls9txt.EEPROM_LO or op.va > mls9txt.EEPROM_HI for op in dops),
        "存在 EEPROM 禁区写")

    # 5) 期望 qword 合并后不丢信息：把 daily 的期望值反解回 op 逐条比对
    exp = expected_qwords(dops)
    back_ok = True
    for op in dops:
        qva = op.va & ~7
        want, mask = exp[qva]
        if op.size == 8:
            if (want & mask) != (op.value & 0xFFFFFFFFFFFFFFFF):
                back_ok = False
                break
        else:
            hi = 1 if (op.va & 4) else 0
            got = (want >> (32 * hi)) & 0xFFFFFFFF if op.size == 4 else want & 0xFFFF
            if got != (op.value & (0xFFFFFFFF if op.size == 4 else 0xFFFF)):
                back_ok = False
                break
    chk(back_ok, "期望 qword 反解与原始 op 不一致")

    # 6) 每个档位的构建器都能跑（不校验条数，档位之间差异很大）
    import mlmode_s9
    for key in sorted(mlmode_s9.MODES):
        try:
            lines, ops = build_mode(key)
            validate(ops)
            chk(len(ops) > 0, "档位 %s 没有写操作" % key)
        except SystemExit as e:
            chk(False, "档位 %s 构建失败：%s" % (key, e))

    print("\n=== s9direct.py selftest ===")
    print("  包条数: " + ", ".join("%s=%d" % (k, counts[k]) for k in ("gates", "menu", "nr0", "daily")))
    print("  Checks: %d PASS / %d FAIL" % (ok, fail))
    if fail == 0:
        print("SELFTEST PASS")
        return 0
    return 1


def cmd_install(a) -> int:
    if a.pack:
        lines, ops = build_pack(a.pack)
        label = PACK_LABEL[a.pack]
    else:
        lines, ops = build_mode(a.mode)
        label = "单档 " + a.mode
    validate(ops)

    est = len(ops) / CMDS_PER_SEC
    if a.dry_run:
        print("[DRY-RUN] %s：%d 行 / %d 条写，预计 %.0f 秒（不含回读）" % (label, len(lines), len(ops), est))
        for ln in lines:
            print("  " + ln)
        print("\n回读将覆盖 %d 个 8B 对齐 qword。" % len(expected_qwords(ops)))
        return 0

    c, port = _open(a.port)
    try:
        _check_camera(c, port)
        print("[%s] 直连注入 %s" % (port, label))
        print("        %d 条写，预计 %.0f 秒" % (len(ops), est))
        t0 = time.time()
        c, sent = _push_ops(c, ops, a.port, print)
        dt = time.time() - t0
        print("  %d 条已发出，用时 %.1fs（%.1f 条/秒）" % (sent, dt, sent / max(dt, 0.001)))

        if getattr(a, "no_verify", False):
            print("  [SKIP] 已按 --no-verify 跳过回读校验")
            print("[%s] %s 注入完成（未校验；断电即复原）" % (port, label))
            return 0

        print("  整段回读校验 ...")
        c, bad = _verify(c, ops, print)
        if bad:
            print("  [FAIL] %d 个 qword 与期望不符：" % len(bad))
            for qva, got, want, mask in bad[:12]:
                print("    0x%09x: 读到 0x%016x，期望 0x%016x（掩码 0x%016x）"
                      % (qva, got, want, mask))
            if len(bad) > 12:
                print("    ... 另有 %d 个" % (len(bad) - 12))
            return 1
        print("  [OK] %d 个 qword 全部一致" % len(expected_qwords(ops)))
        print("[%s] %s 注入完成并校验通过（100%% RAM，断电即复原）" % (port, label))
        if a.pack in ("menu", "daily"):
            print("提示：在相机菜单里切一次录制格式或切一次 PAL/NTSC，让 UI 重读菜单表。")
        return 0
    finally:
        try:
            c.close()
        except Exception:
            pass


def cmd_status(a) -> int:
    """读全量站点状态：fw qword（mlunlock 的 8 项）+ NR0 的 28 个站点。"""
    import mlunlock_s9
    import mlnr0_v2

    c, port = _open(a.port)
    try:
        _check_camera(c, port)
        print("=== s9direct.py status (%s) ===" % port)

        _, fw_ops = mlunlock_s9.build_plan("all")
        print("\n-- 菜单 / 门槛 / 格式槽（%d 项）--" % len(fw_ops))
        for va, stk, pat, lbl in fw_ops:
            cur = struct.unpack("<Q", mp._dq_bytes(c, va, 8))[0]
            st = "PATCHED" if cur == pat else ("STOCK  " if cur == stk else "OTHER  ")
            print("  [%s] 0x%09x = 0x%016x  (%s)" % (st, va, cur, lbl))

        p06_path, p06 = mlnr0_v2._load_p06()
        plan = mlnr0_v2._build_qword_plan(mlnr0_v2._select_sites("full"), p06)
        print("\n-- 降噪 / 锐化（%d 个 qword，%d 站点）--"
              % (len(plan), len(mlnr0_v2._select_sites("full"))))
        n_pat = n_stk = n_oth = 0
        for qva, (stk_q, pat_q, names) in plan:
            cur = struct.unpack("<Q", mp._dq_bytes(c, qva, 8))[0]
            if cur == pat_q:
                n_pat += 1
            elif cur == stk_q:
                n_stk += 1
            else:
                n_oth += 1
                print("  [OTHER  ] 0x%09x = 0x%016x  (期望 stock 0x%016x / patch 0x%016x) %s"
                      % (qva, cur, stk_q, pat_q, ",".join(names)))
        print("  PATCHED=%d  STOCK=%d  OTHER=%d" % (n_pat, n_stk, n_oth))
        return 0
    finally:
        try:
            c.close()
        except Exception:
            pass


def cmd_restore(a) -> int:
    """还原：先 fw qword（mlunlock 的逆序，指针先复原），再 NR0 站点。

    --feature 必须透传：只还原菜单类补丁时不能顺手把降噪也复原了。
    """
    import mlunlock_s9
    import mlnr0_v2

    feature = getattr(a, "feature", "all") or "all"
    rc = mlunlock_s9.cmd_restore(feature, a.port)
    if rc != 0:
        return rc

    # 降噪站点只有 all / nr0 语义下才动；menu 系还原不碰它
    if feature not in ("all",):
        print("[%s] feature=%s：降噪/锐化站点不在本次还原范围内，保持不变"
              % (a.port or "auto", feature))
        return 0

    c, port = _open(a.port)
    try:
        _check_camera(c, port)
        p06_path, p06 = mlnr0_v2._load_p06()
        plan = mlnr0_v2._build_qword_plan(mlnr0_v2._select_sites("full"), p06)
        restored = 0
        for qva, (stk_q, pat_q, names) in reversed(plan):
            cur = struct.unpack("<Q", mp._dq_bytes(c, qva, 8))[0]
            if cur == stk_q:
                continue
            mp._eq_bytes(c, qva, struct.pack("<Q", stk_q))
            rb = struct.unpack("<Q", mp._dq_bytes(c, qva, 8))[0]
            if rb != stk_q:
                raise SystemExit("还原不符 @0x%09x：读到 0x%016x，期望 0x%016x"
                                 % (qva, rb, stk_q))
            print("  [RST ] 0x%09x -> 0x%016x (%s)" % (qva, stk_q, ",".join(names)))
            restored += 1
        print("[%s] 降噪/锐化还原完成（%d 个 qword）" % (port, restored))
        print("[%s] 全部站点已回原厂状态。" % port)
        return 0
    finally:
        try:
            c.close()
        except Exception:
            pass


def main() -> int:
    ap = argparse.ArgumentParser(
        description="DC-S9 FW 0210 直连注入器（不经 SD 卡，稳定路径）")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list")
    sub.add_parser("selftest")

    pi = sub.add_parser("install")
    g = pi.add_mutually_exclusive_group(required=True)
    g.add_argument("--pack", choices=sorted(PACKS))
    g.add_argument("--mode", default=None)
    pi.add_argument("--port", default=None)
    pi.add_argument("--dry-run", action="store_true")
    pi.add_argument("--no-verify", action="store_true",
                    help="跳过整段回读校验（快，但无法确认是否真的写进去）")

    pm = sub.add_parser("mode")
    pm.add_argument("key")
    pm.add_argument("--port", default=None)
    pm.add_argument("--dry-run", action="store_true")
    pm.add_argument("--no-verify", action="store_true",
                    help="跳过整段回读校验")

    ps = sub.add_parser("status")
    ps.add_argument("--port", default=None)

    pr = sub.add_parser("restore")
    pr.add_argument("--feature",
                    choices=("all", "menu", "prores-menu", "alli-menu", "reclimit"),
                    default="all",
                    help="all=连降噪站点一起复原；menu 系只复原菜单类补丁")
    pr.add_argument("--port", default=None)

    args = ap.parse_args()

    if args.cmd == "list":
        return cmd_list(args)
    if args.cmd == "selftest":
        return cmd_selftest(args)
    if args.cmd == "install":
        if args.mode:
            return cmd_install(argparse.Namespace(
                pack=None, mode=args.mode, port=args.port, dry_run=args.dry_run))
        return cmd_install(args)
    if args.cmd == "mode":
        return cmd_install(argparse.Namespace(
            pack=None, mode=args.key, port=args.port, dry_run=args.dry_run))
    if args.cmd == "status":
        return cmd_status(args)
    if args.cmd == "restore":
        return cmd_restore(args)
    return 1


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""mlmode_verify.py - 逐档回归：把模式 .TXT 推上卡、触发、静置，再逐 qword 回读比对。

对每个模式:
  1) 从 mlmode_s9 编译出该档全部 (va, stock, patch) qword 期望值
  2) mls9txt push 上传对应 S9_<MODE>.TXT
  3) mls9txt run 触发并按 qword 数估算静置时间 (+8s 余量)
  4) 逐 qword 回读, 与 patch 值比对, 报告 mismatch

用法:
  python mlmode_verify.py --all
  python mlmode_verify.py --modes cs6k_25p 3kog_2976
  python mlmode_verify.py --all --dry-run      # 只打印计划不动机器
"""

from __future__ import annotations

import argparse
import sys
import time

import mlmode_s9
import mlprores


def expected_qwords(key: str):
    p06p, p06, p09p, p09 = mlmode_s9._load_bins()
    return mlmode_s9._compile_qwords(mlmode_s9.MODES[key]["build"](False), p06, p09)


def read_and_compare(c, qwords, verbose: bool = True):
    bad = []
    for qva, _stock, patch, _scr in qwords:
        if _stock == patch:
            continue
        got = int.from_bytes(mlprores._dq_bytes(c, qva, 8), "little")
        if got != patch:
            bad.append((qva, got, patch))
    return bad


_PORT = None


def _reopen(port=None):
    import mlprores
    h, _p = mlprores._open_console(port)
    return h


def _push(c, name: str) -> int:
    """把 dist_txt_card/<name> 经 XMODEM 传到相机, 复用调用方已打开的串口句柄。

    串口是独占资源: 这里绝不能再 CreateFile 一次 (ERROR_ACCESS_DENIED = 5),
    所以直接内联 XMODEM 而不是调用 mls9txt.cmd_push (后者会自己开句柄)。
    """
    import io
    import os
    import time
    from xmodem import XMODEM
    import mls9txt

    path = os.path.join(mls9txt.outdir(), name)
    if not os.path.isfile(path):
        print("  [MISS] %s" % name)
        return 1
    payload = open(path, "rb").read()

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

    mlprores._cmd(c, "", 0.5)
    c.write("rx A:\\" + name + "\r")
    time.sleep(0.8)
    c.read(1.0, 0.2)
    ok = XMODEM(getc, putc).send(io.BytesIO(payload), retry=25)
    time.sleep(0.6)
    c.read(0.8, 0.2)
    print("  %-22s %5d B -> %s" % (name, len(payload), "OK" if ok else "FAIL"))
    return 0 if ok else 1


def run_one(c, key: str, port=None, dry: bool = False) -> bool:
    qw = expected_qwords(key)
    n_lines = sum(1 for _s, p, _x in ((0, q[2], 0) for q in qw) if _s is not None)
    n_lines = len(qw)
    settle = int(n_lines / 6.6) + 10
    name = "S9_" + key.upper() + ".TXT"
    print("\n=== %-18s %3d qwords, settle %ds" % (key, n_lines, settle))
    if dry:
        return True

    import mls9txt
    import mlconsole

    class A:
        port = None
        files = [name]

    rc = _push(c, name)
    if rc != 0:
        print("  push FAILED")
        return False

    try:
        mlprores._cmd(c, "", 0.5)
        c.write("script A:\\" + name + "\r")
        time.sleep(1.5)
        c.read(1.0, 0.3)
    except OSError:
        pass

    time.sleep(settle)
    bad = read_and_compare(c, qw)
    total = len(qw)
    if bad:
        print("  MISMATCH %d/%d" % (len(bad), total))
        for qva, got, want in bad[:6]:
            print("    %012x got=%016x want=%016x" % (qva, got, want))
        return False
    print("  OK  %d/%d" % (total, total))
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--modes", nargs="*", default=None)
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--port", default=None)
    a = ap.parse_args()

    keys = sorted(mlmode_s9.MODES) if a.all else (a.modes or [])
    if not keys:
        print("use --all or --modes <key> ...")
        return 1

    c, port = mlprores._open_console(a.port)
    ok = fail = 0
    try:
        for k in keys:
            if k not in mlmode_s9.MODES:
                print("unknown mode %s" % k)
                fail += 1
                continue
            okc = run_one(c, k, a.port, a.dry_run)
            if okc:
                ok += 1
            else:
                fail += 1
    finally:
        if c is not None:
            c.close()
    print("\n==== %d OK, %d FAIL ====" % (ok, fail))
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""s9direct.py 传输层回归 —— 不接相机，用假串口跑真实代码路径。

覆盖:
  A 正常下发：条数正确、每条都等到回显
  B 链路掉线：自动重连，且**重连后的新句柄被后续调用使用**（曾是个 bug：
    _reopen 的返回值只赋给局部变量，调用方仍拿旧句柄）
  C 回读比对：值全对 -> 无不符项
  D 回读比对：值被改 -> 精确报出地址、got、want、掩码
  E 回读中途掉线：重连后续读，不丢段
  F 部分覆盖写（4B / 2B）的掩码语义：只比对应字节，不动另一半
  G 期望表构造：同 qword 多个 op 时按位或合并掩码

用法: python -X utf8 tools/_s9direct_transport_test.py
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import s9direct as sd


# --------------------------------------------------------------- fake serial
class FakeConsole:
    """模拟相机 shell。drop_at 里的序号上抛 OSError 模拟掉线。"""

    instances = []

    def __init__(self, port="FAKE", drop_at=(), corrupt=(), drop_read_at=()):
        self.port = port
        self.drop_at = set(drop_at)
        self.corrupt = dict(corrupt)
        self.drop_read_at = set(drop_read_at)
        self.writes = []          # 收到的完整命令行
        self.reads = []           # 收到的 dq 地址
        self.closed = False
        self.mem = {}
        FakeConsole.instances.append(self)

    def write(self, text):
        n = len(self.writes) + 1
        if n in self.drop_at:
            raise OSError("simulated link drop")
        self.writes.append(text.strip())

    def read(self, timeout=0.2, idle=0.1):
        return b""

    def close(self):
        self.closed = True

    # 供 _dq_bytes 用：它走 _cmd -> c.write / c.read，再正则解析
    def dq(self, addr, nbytes):
        n = len(self.reads) + 1
        if n in self.drop_read_at:
            raise OSError("simulated read drop")
        self.reads.append(addr)
        out = bytearray()
        for off in range(0, nbytes, 16):
            q0 = self.mem.get(addr + off, 0)
            q1 = self.mem.get(addr + off + 8, 0)
            if (addr + off) in self.corrupt:
                q0 = self.corrupt[addr + off]
            if (addr + off + 8) in self.corrupt:
                q1 = self.corrupt[addr + off + 8]
            out += struct.pack("<QQ", q0, q1)
        return bytes(out[:nbytes])


class FakeLink:
    """把 mlprores._cmd / _dq_bytes 换成走 FakeConsole，其余逻辑用真的。"""

    def __init__(self, console_factory):
        self.factory = console_factory
        self.current = console_factory()
        self.reopens = 0

    def open(self, port_arg):
        return self.current, self.current.port

    def reopen(self, old, port_arg):
        self.reopens += 1
        new = self.factory()
        # 把已写进旧假串口的内存搬过去，模拟相机侧状态在重连后仍然存在
        new.mem = dict(old.mem)
        self.current = new
        return new

    def cmd(self, c, text, wait=0.6):
        c.write(text)
        if text.startswith("eq "):
            p = text.split()
            c.mem[int(p[1], 16)] = int(p[2], 16)
        elif text.startswith("ed "):
            p = text.split()
            va, w = int(p[1], 16), int(p[2], 16)
            qva = va & ~7
            cur = c.mem.get(qva, 0)
            hi = 1 if (va & 4) else 0
            mask = 0xFFFFFFFF << (32 * hi)
            c.mem[qva] = (cur & ~mask) | ((w & 0xFFFFFFFF) << (32 * hi))
        return ">"

    def dq_bytes(self, c, addr, nbytes):
        return c.dq(addr, nbytes)


results = []


def check(name, cond, detail=""):
    results.append((name, bool(cond)))
    print("  %s  %s%s" % ("PASS" if cond else "FAIL", name, ("  — " + detail) if detail else ""))


def patch(link):
    sd._open = link.open
    sd._reopen = link.reopen
    sd._send = lambda c, line: link.cmd(c, line, sd.WRITE_WAIT)
    sd.mp._dq_bytes = lambda c, addr, nbytes: link.dq_bytes(c, addr, nbytes)


def main():
    lines, ops = sd.build_pack("gates")
    print("=== 包: gates（%d 条）===" % len(ops))

    print("\n=== A: 正常下发 ===")
    link = FakeLink(FakeConsole)
    patch(link)
    c, port = sd._open(None)
    c, sent = sd._push_ops(c, ops, None, lambda s: None)
    check("发出条数 == op 条数", sent == len(ops), "%d vs %d" % (sent, len(ops)))
    check("每条命令都到达相机", len(link.current.writes) == len(ops))

    print("\n=== B: 链路掉线后新句柄必须被后续调用使用 ===")
    # 第 3 条掉线一次；重连出来的新串口必须健康，否则测的是"永远坏"
    first = [True]

    def factory():
        if first[0]:
            first[0] = False
            return FakeConsole(drop_at=(3,))
        return FakeConsole()
    link = FakeLink(factory)
    patch(link)
    c, port = sd._open(None)
    old_obj = c
    c, sent = sd._push_ops(c, ops, None, lambda s: None)
    check("掉线后仍发完全部条数", sent == len(ops), "%d vs %d" % (sent, len(ops)))
    check("发生了重连", link.reopens == 1, "reopens=%d" % link.reopens)
    check("返回的句柄是新对象", c is not old_obj, "c=%r old=%r" % (id(c), id(old_obj)))
    check("新句柄是当前活跃的那个", c is link.current)

    print("\n=== C: 回读全对 ===")
    link = FakeLink(FakeConsole)
    patch(link)
    c, port = sd._open(None)
    c, sent = sd._push_ops(c, ops, None, lambda s: None)
    c, bad = sd._verify(c, ops, lambda s: None)
    check("无不符项", len(bad) == 0, "bad=%d" % len(bad))
    check("回读次数 > 0", len(link.current.reads) > 0, "dq=%d" % len(link.current.reads))

    print("\n=== D: 值被改必须精确报出 ===")
    exp = sd.expected_qwords(ops)
    target = sorted(exp)[2]
    want, mask = exp[target]
    link = FakeLink(lambda: FakeConsole(corrupt={target: (want ^ 0xFF)}))
    patch(link)
    c, port = sd._open(None)
    c, sent = sd._push_ops(c, ops, None, lambda s: None)
    c, bad = sd._verify(c, ops, lambda s: None)
    check("报出 1 个不符", len(bad) == 1, "bad=%d" % len(bad))
    if bad:
        qva, got, w, m = bad[0]
        check("地址正确", qva == target, "0x%09x vs 0x%09x" % (qva, target))
        check("got 正确", got == (want ^ 0xFF), "0x%016x" % got)
        check("want 正确", w == want, "0x%016x" % w)
        check("mask 正确", m == mask, "0x%016x" % m)

    print("\n=== E: 回读中途掉线要续读 ===")
    first_r = [True]

    def factory_r():
        if first_r[0]:
            first_r[0] = False
            return FakeConsole(drop_read_at=(1,))
        return FakeConsole()

    link = FakeLink(factory_r)
    patch(link)
    c, port = sd._open(None)
    c, sent = sd._push_ops(c, ops, None, lambda s: None)
    c, bad = sd._verify(c, ops, lambda s: None)
    check("续读后无不符项", len(bad) == 0, "bad=%d" % len(bad))
    check("回读发生了重连", link.reopens == 1, "reopens=%d" % link.reopens)

    print("\n=== F: 4B 部分覆盖的掩码语义 ===")
    # 手工造一个 ed op：只覆盖低 32 位，高 32 位必须保持原值
    va = 0x11E5B4000
    ed_op = sd.Op(va, 4, 0x11223344, "ed 11e5b4000 11223344")
    exp = sd.expected_qwords([ed_op])
    want, mask = exp[va]
    check("掩码只覆盖低 32 位", mask == 0xFFFFFFFF, "mask=0x%016x" % mask)
    check("期望值等于写入值", want == 0x11223344, "want=0x%016x" % want)
    # 高 32 位任意值都应判为一致
    check("高 32 位不影响判定",
          (0xDEADBEEF_00000000 | 0x11223344) & mask == want & mask)
    # 低 32 位差一位必须判为不一致
    check("低 32 位差一位判不一致",
          ((0x11223345) & mask) != (want & mask))

    print("\n=== G: 同 qword 多 op 合并掩码 ===")
    lo = sd.Op(0x11E5B4000, 4, 0xAAAA0000, "ed 11e5b4000 aaaa0000")
    hi = sd.Op(0x11E5B4004, 4, 0xBBBB0000, "ed 11e5b4004 bbbb0000")
    exp = sd.expected_qwords([lo, hi])
    check("合并成 1 个 qword", len(exp) == 1, "n=%d" % len(exp))
    want, mask = exp[0x11E5B4000]
    check("掩码覆盖全 64 位", mask == 0xFFFFFFFFFFFFFFFF, "mask=0x%016x" % mask)
    check("值按位拼装正确", want == 0xBBBB0000_AAAA0000, "want=0x%016x" % want)

    fails = sum(1 for _, ok in results if not ok)
    print("\n=== 总判定: %s (%d/%d) ===" % ("PASS" if fails == 0 else "FAIL",
                                          len(results) - fails, len(results)))
    return 0 if fails == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

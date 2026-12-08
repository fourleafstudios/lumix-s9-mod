#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""
mls9keep.py — S9「长效保持」载荷生成器（suspend-to-RAM 快照）

要解决的问题
------------
现在每次开机都要插电脑跑一遍 S9AUTO.TXT（串口 eq 命令，约 100 秒）。
相机正常电源开关是**待机保持**（DRAM 自刷新），RAM 里的补丁本来就该活到
下一次开机；真正缺的只是"开机时自动把补丁写回 RAM"这一环。

本工具只解决这一环，不引入任何新的 eMMC 业务写入面：

  A:\S9KEEP.DAT   快照文件（自校验、按记录回放）
  bootdeposit.bin 2048B imgs（交给 mls9emmcd.py 走已验证的 7 步链）
  S9KEEP.TXT      文本版（走 mls9txt.py push/run，用于先验证快照内容）

与 mls9emmcd.py 的分工
----------------------
  mls9emmcd : 负责写 eMMC 的 7 步链（install-1..7），只做一次，不可逆。
  mls9keep  : 负责"boot 阶段从卡里读快照并写回 DRAM"的载荷与数据文件。

设计红线
--------
* 只写 P05/P06/P09/scratch，绝不写 EEPROM 镜像区 0x10F810000..0x10F9163FF。
* 绝不写 eMMC 业务内容；eMMC 只承载 boot 段的 4 个 512B 扇区（与
  mls9emmcd 已有的写面完全一致）。
* 快照带 FNV-1a32 自校验 + 版本号；校验失败即放弃（返回负码），
  原厂流程照常继续。

用法
----
    python mls9keep.py build            生成 dist_keep/
    python mls9keep.py verify           逐字节核对快照与期望补丁
    python mls9keep.py selftest         unicorn 仿真 boot 段
    python mls9keep.py txt             生成文本脚本版
"""
from __future__ import annotations

import argparse
import os
import struct
import sys
from typing import Dict, List, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import mls9emmcd as E


class Asm64(E.Asm64):
    """补两个 mls9emmcd 没实现的助记符（eor / strb 等）。"""

    def label(self, name):
        # fixup 里允许 label 返回 None；这里统一返回 None，保证 labels 全是 str
        self.labels[name] = len(self.buf)
        return None

    def eor_reg(self, rd, rn, rm, sf=0):
        self._emit(0x4A000000 | (0x80000000 if sf else 0) | (rm << 16) | (rn << 5) | rd)

    def mov_imm(self, rd, imm, sf=1):
        """覆盖父类：按 16 位分段装配（父类 movz/movk 编码都是错的）。"""
        if not sf and imm > 0xFFFFFFFF:
            raise ValueError("imm > 32bit with sf=0")
        self.movz(rd, imm & 0xFFFF, 0, sf)
        for sh in (16, 32, 48):
            part = (imm >> sh) & 0xFFFF
            if part:
                self.movk(rd, part, sh, sf)

    def movz(self, rd, imm16, shift=0, sf=1):
        """MOVZ Rd, #imm16, LSL #shift。sf=1 基址 0xD2800000，sf=0 基址 0x52800000。"""
        base = 0xD2800000 if sf else 0x52800000
        self._emit(base | ((shift // 16) << 21) | (imm16 << 5) | rd)

    def movk(self, rd, imm16, shift=0, sf=1):
        """MOVK Rd, #imm16, LSL #shift（保留其余位）。sf=1 基址 0xF2800000，sf=0 基址 0x72800000。"""
        base = 0xF2800000 if sf else 0x72800000
        self._emit(base | ((shift // 16) << 21) | (imm16 << 5) | rd)

    def movn(self, rd, imm16, shift=0, sf=1):
        base = 0x92800000 if sf else 0x12800000
        self._emit(base | ((shift // 16) << 21) | (imm16 << 5) | rd)

    def add64(self, rd, rn, rm):
        """ADD Xd, Xn, Xm（父类 add_reg 的基址 0x0B000000 是 32 位 ADD）。"""
        self._emit(0x8B000000 | (rm << 16) | (rn << 5) | rd)

    def mul32(self, rd, rn, rm):
        """MUL Wd,Wn,Wm（Ra=31）。父类 mul_reg 的基址漏了 Ra 字段，实际是 MADD Wd,Wn,Wm,W0。"""
        self._emit(0x1B007C00 | (rm << 16) | (rn << 5) | rd)

    def madd_reg(self, rd, rn, rm, ra, sf=0):
        """MADD Rd, Rn, Rm, Ra。注意：mls9emmcd.mul_reg 实际编码的就是 madd 且 Ra=x0。"""
        self._emit(0x1B000000 | (0x80000000 if sf else 0) | (rm << 16)
                   | (ra << 10) | (rn << 5) | rd)

    def finish(self, va_base=0):
        """父类 finish() 假定 labels 值全是 str；这里先洗干净再调用。"""
        self.labels = {k: v for k, v in self.labels.items() if isinstance(k, str)}
        return super().finish(va_base)


COND_EQ, COND_NE, COND_LO, COND_HS = 0, 1, 3, 2
COND_LT, COND_GE, COND_LE, COND_GT = 11, 10, 13, 12
COND_LS, COND_HI = 9, 8

# ---------------------------------------------------------------- 快照格式
KEEP_MAGIC = b"S9KP"
KEEP_VER = 1
KEEP_NAME = "S9KEEP.DAT"
KEEP_PATH = b"A:\\S9KEEP.DAT\x00"

HDR_SIZE = 0x10
REC_SIZE = 8
REC_MAX = 664                    # 664*8 = 5312B < BUF_MAX(45056)，留足余量

# boot 段在 imgs 里的位置。imgs[k] -> RAM 0x11E5AA2D0 + (k-1)
# k=305 是 stub(mls9emmcd)，k=1585 是 glue；boot 段取 k=40，与两者都不重叠。
EXT_IN = 0x777
EXT_OUT = 0x770

K_BOOT = 900                        # imgs 索引 → RAM 0x11E5AA653（boot 段，读 S9KEEP.DAT）
K_STUB2 = 1497                      # chain 布局的第二个业务 stub → RAM 0x11E5AA8A8（避开 boot 与 glue）
BOOT_MAX = 1024

# 链式布局：imgs 2048B（原 vendor 边界）+ 24B 新版后 chain glue（落 RAM 0x11E5AA900）
GLUE_CHAIN_OFF = 1585          # chain glue 落在 RAM 0x11E5AA900（= E.K_GLUE）
IMG_CHAIN_SIZE = 2048
GLUE_CHAIN_MAX = 256


# ---------------------------------------------------------------- boot 段
def build_boot(path_bytes: bytes = None) -> bytes:
    """boot 段：读 path_bytes（默认 A:\\S9KEEP.DAT）→ 校验头/FNV → 逐条写回 → 刷 I-cache。

    入口：glue 的 blr x8；返回 w0 = 0 成功 / 负失败码。
    """
    a = Asm64()

    Lfail_open = "fail_open"
    Lfail_hdr = "fail_hdr"
    Lfail_body = "fail_body"
    Lguard = "guard"
    Ldone = "done"
    Lloop = "loop"
    Lloop_ok = "loop_ok"
    Lfnv = "fnv"
    Lfnv_end = "fnv_end"

    # boot 段自己会 bl read_file，必须保护 x29/x30（否则 LR 被覆盖 → 返回地址错乱/死循环）
    # 且 x19 是 callee-saved 且 glue 用它持有 0x11E5AAA04，boot 绝不能污染它 →
    # 缓冲指针改用 caller-saved 的 x25。
    a.stp_pre64(29, 30, 31, -0x20)
    a.stp_pre64(25, 24, 31, -0x20)
    a.stp_pre64(27, 26, 31, -0x20)

    # --- 读卡
    a.mov_imm(25, E.BUF_VA)              # x19 = 读入缓冲
    a.adr(0, "Lpath")                    # x0 = 路径（标签名须以 Lpath 开头）
    a.mov_reg(1, 25)                     # x1 = buf
    a.mov_imm(2, E.BUF_MAX, sf=0)        # w2 = max
    a.mov_imm(16, E.READ_FILE)
    a.blr(16)
    a.cmp_imm(0, 0, sf=1)
    a.b_cond(COND_LE, Lfail_open)

    # --- 头校验
    a.ldr_imm32(3, 25, 0)
    a.mov_imm(4, 0x3953, sf=0)           # "9S" = S9（低 16 位）
    a.movk(4, 0x504B, 16, sf=0)          # "KP" = KP（高 16 位）
    a.cmp_reg(3, 4, sf=0)
    a.b_cond(COND_NE, Lfail_hdr)
    a.ldr_imm32(3, 25, 4)
    a.cmp_imm(3, KEEP_VER, sf=0)
    a.b_cond(E.COND_NE, Lfail_hdr)
    a.ldr_imm32(24, 25, 8)               # x24 = count
    a.cmp_imm(24, REC_MAX, sf=0)
    a.b_cond(COND_HI, Lfail_hdr)

    # --- body FNV-1a32
    a.mov_imm(5, E.BUF_VA + HDR_SIZE)    # p
    a.lsl_imm(6, 24, 3, sf=1)            # x6 = count*8
    a.add64(6, 5, 6)                     # end（必须 64 位，父类 add_reg 是 32 位）
    a.mov_imm(7, 0x811C9DC5, sf=0)       # hash（32 位，避免高位脏值）
    a.mov_imm(10, 16777619, sf=0)        # FNV prime（w10 在循环内复用）
    a.label(Lfnv)
    a.cmp_reg(5, 6, sf=1)
    a.b_cond(COND_HS, Lfnv_end)
    a.ldrb(8, 5)
    a.eor_reg(7, 7, 8, sf=0)
    a.mul32(7, 7, 10)
    a.add_imm(5, 5, 1, sf=1)
    a.b(Lfnv)
    a.label(Lfnv_end)
    a.ldr_imm32(3, 25, 12)
    a.cmp_reg(7, 3, sf=0)
    a.b_cond(COND_NE, Lfail_body)

    # --- 回放
    a.mov_imm(26, E.RAM_HI)              # x26 = 0x1_0000_0000（caller-saved，不碰 glue 的 x20）
    a.add_imm(21, 25, HDR_SIZE, sf=1)    # 记录指针
    a.mov_reg(22, 24)                    # 剩余条数
    a.label(Lloop)
    a.cbz(22, Ldone, sf=1)
    a.ldr_imm32(11, 21, 0)               # va_lo
    a.ldr_imm32(12, 21, 4)               # value
    a.mov_imm(13, E.EEP_LO, sf=0)
    a.cmp_reg(11, 13, sf=0)              # w11 - w13
    a.b_cond(COND_LO, Lloop_ok)          # w11 < LO  → 安全，直接放行
    a.mov_imm(13, E.EEP_HI, sf=0)
    a.cmp_reg(11, 13, sf=0)
    a.b_cond(COND_HS, Lloop_ok)          # w11 >= HI → 安全，放行
    a.b(Lguard)                          # 落在 [LO, HI) → 命中护栏
    a.label(Lloop_ok)
    a.add64(23, 11, 26)                  # x23 = va
    a.str_imm32(12, 23, 0)
    a.dc_cvac(23)
    a.add_imm(21, 21, REC_SIZE, sf=1)
    a.sub_imm(22, 22, 1, sf=1)
    a.b(Lloop)

    a.label(Ldone)
    a.dsb_sy()
    a.mov_imm(16, E.IC_IALLU)
    a.blr(16)                            # ic iallu; dsb sy; isb; ret —— x30 已被我们保存
    a.mov_imm(0, 0, sf=0)
    a.ldp_post64(27, 26, 31, 0x20)
    a.ldp_post64(25, 24, 31, 0x20)
    a.ldp_post64(29, 30, 31, 0x20)
    a.ret()

    a.label(Lguard)
    a.mov_imm(0, (-0xEE01) & 0xFFFFFFFF, sf=0)
    a.ldp_post64(27, 26, 31, 0x20)
    a.ldp_post64(25, 24, 31, 0x20)
    a.ldp_post64(29, 30, 31, 0x20)
    a.ret()

    a.label(Lfail_open)
    a.mov_imm(0, (-0xEEE1) & 0xFFFFFFFF, sf=0)
    a.ldp_post64(27, 26, 31, 0x20)
    a.ldp_post64(25, 24, 31, 0x20)
    a.ldp_post64(29, 30, 31, 0x20)
    a.ret()

    a.label(Lfail_hdr)
    a.mov_imm(0, (-0xEEE2) & 0xFFFFFFFF, sf=0)
    a.ldp_post64(27, 26, 31, 0x20)
    a.ldp_post64(25, 24, 31, 0x20)
    a.ldp_post64(29, 30, 31, 0x20)
    a.ret()

    a.label(Lfail_body)
    a.mov_imm(0, (-0xEEE3) & 0xFFFFFFFF, sf=0)
    a.ldp_post64(27, 26, 31, 0x20)
    a.ldp_post64(25, 24, 31, 0x20)
    a.ldp_post64(29, 30, 31, 0x20)
    a.ret()

    a.label("Lpath")
    a.bytes(path_bytes if path_bytes else KEEP_PATH)
    blob = a.finish()
    if len(blob) > BOOT_MAX:
        raise SystemExit("boot 段超预算: %dB > %dB" % (len(blob), BOOT_MAX))
    return blob


def _fnv1a32(buf: bytes, h: int = 0x811C9DC5) -> int:
    for b in buf:
        h = ((h ^ b) * 0x01000193) & 0xFFFFFFFF
    return h


def build_keep_file(records: List[Tuple[int, int]]) -> bytes:
    """生成 A:\\S9KEEP.DAT。records = [(va, u32 value)]"""
    if len(records) > REC_MAX:
        raise SystemExit("记录数超上限: %d > %d" % (len(records), REC_MAX))
    body = b"".join(struct.pack("<II", va & 0xFFFFFFFF, val & 0xFFFFFFFF)
                    for va, val in records)
    return struct.pack("<4sIII", KEEP_MAGIC, KEEP_VER, len(records),
                       _fnv1a32(body)) + body


def parse_keep_file(data: bytes) -> List[Tuple[int, int]]:
    magic, ver, count, fnv = struct.unpack_from("<4sIII", data, 0)
    assert magic == KEEP_MAGIC, "bad magic %r" % magic
    assert ver == KEEP_VER, "bad ver %d" % ver
    body = data[HDR_SIZE:HDR_SIZE + count * REC_SIZE]
    assert len(body) == count * REC_SIZE, "truncated"
    assert _fnv1a32(body) == fnv, "fnv mismatch"
    return [struct.unpack_from("<II", body, i * REC_SIZE) for i in range(count)]


# ---------------------------------------------------------------- 补丁清单
RANGES = [
    (0x10F925E00, 46923776, "P05"),
    (0x11C336000, 36127440, "P06"),
    (0x11ECF6000, 8257536, "P09"),
    (0x11E5AB000, 0x9000, "scratch"),
    (0x11E5B4000, 0x2000, "scr-menu"),
    (0x11E5B6000, 0xA000, "scr-ctu"),
]
EEP_LO = 0x10F810000
EEP_HI = 0x10F916400


def _writable(va: int) -> str:
    if EEP_LO <= va < EEP_HI:
        raise ValueError("EEPROM 禁区: 0x%09x" % va)
    for lo, size, name in RANGES:
        if lo <= va < lo + size:
            return name
    raise ValueError("地址 0x%09x 不在任何可写区间" % va)


def collect_records(which: str = "daily") -> List[Tuple[int, int]]:
    """把补丁编译成 (va, u32) 记录；每个 64 位 qword 拆成两条。

    数据源与 mls9txt.py 完全同源，所以快照与现役文本包逐字节等价。
    """
    import mls9txt

    scripts = []
    if which in ("daily", "s0b"):
        scripts.append(mls9txt.build_s0b())
    if which in ("daily", "menu"):
        scripts.append(mls9txt.build_menu())
    if which in ("daily", "nr0"):
        scripts.append(mls9txt.build_s1())

    recs: List[Tuple[int, int]] = []
    for scr in scripts:
        for line in scr.lines:
            parts = line.split()
            if not parts:
                continue
            op = parts[0]
            if op == "eq" and len(parts) == 3:
                va = int(parts[1], 16)
                q = int(parts[2], 16)
                _writable(va)
                _writable(va + 4)
                recs.append((va, q & 0xFFFFFFFF))
                recs.append((va + 4, (q >> 32) & 0xFFFFFFFF))
            elif op == "ed" and len(parts) == 3:
                va = int(parts[1], 16)
                w = int(parts[2], 16)
                _writable(va)
                recs.append((va, w & 0xFFFFFFFF))
            elif op == "ew" and len(parts) == 3:
                va = int(parts[1], 16)
                h = int(parts[2], 16)
                _writable(va)
                recs.append((va, h & 0xFFFF))
            else:
                continue
    # 同一 VA 重复出现时保留最后一次（与顺序回放语义一致），再按 VA 升序
    # 升序的意义：qword 低半写入一定在其高半之前，不会出现 8B 混合态
    dedup: Dict[int, int] = {}
    for va, val in recs:
        dedup[va] = val
    return sorted(dedup.items())



def build_deposit_with_boot(boot: bytes, stub: bytes) -> bytes:
    """imgs 2048B：k=0 终止符，boot@K_BOOT，stub@K_STUB，glue@K_GLUE（vendor 语义）。"""
    glue = E.build_glue()
    imgs = bytearray(E.IMG_SIZE)
    imgs[0] = 0x00
    imgs[K_BOOT:K_BOOT + len(boot)] = boot
    imgs[E.K_STUB:E.K_STUB + len(stub)] = stub
    imgs[E.K_GLUE:E.K_GLUE + len(glue)] = glue
    return bytes(imgs)


def build_deposit_chain(boot: bytes, stub: bytes) -> bytes:
    """2072B imgs（38 扇区）：前 2048B 与原布局一致，chain glue 138 扇区后。

    装载部署（install-1..4 写 0x3ABB200..0x3ABB400，continuation 写 0x3ABB400 起）。
    """
    imgs = bytearray(E.IMG_SIZE)
    imgs[0] = 0x00
    imgs[K_BOOT:K_BOOT + len(boot)] = boot
    imgs[E.K_STUB:E.K_STUB + len(stub)] = stub
    glue = build_chain_glue()
    if len(glue) > GLUE_CHAIN_MAX:
        raise SystemExit("chain glue %dB > %dB" % (len(glue), GLUE_CHAIN_MAX))
    # chain glue 直接落在原 vendor glue 的位置 → RAM 0x11E5AA900（install-7 的 bl 目标，硬约束）
    imgs[E.K_GLUE:E.K_GLUE + len(glue)] = glue
    return bytes(imgs)


def build_chain_glue() -> bytes:
    """三段式 glue：先跑 boot 段（读卡恢复），再跑原 stub（业务补丁），再交回原厂。"""
    a = E.Asm64()
    a.mov_imm(20, 0x4250, sf=0)
    a.movk(20, 0x5339, 16, sf=0)          # w20 = 'S9RP'
    a.mov_imm(21, 0xAA00, sf=1)
    a.movk(21, 0x1E5A, 16, sf=1)
    a.movk(21, 1, 32, sf=1)               # x21 = 0x11E5AAA00
    a.mov_imm(19, 0xAA04, sf=1)
    a.movk(19, 0x1E5A, 16, sf=1)
    a.movk(19, 1, 32, sf=1)               # x19 = 0x11E5AAA04
    a.stp_pre64(29, 30, 31, -0x30)
    a.str_imm64(21, 31, 0x10)
    a.mov_imm(8, 0x210, sf=0)
    a.stur64(21, 19, -4)
    a.str_imm32(31, 19, 0)
    a.str_imm32(31, 19, 4)
    a.str_imm32(8, 19, 8)
    a.dc_cvac(21)
    a.dsb_sy()
    # 1) boot 段（读卡恢复补丁到 DRAM）
    a.mov_imm(8, E.DEPOSIT_BASE + (K_BOOT - 1), sf=1)
    a.blr(8)
    # 2) 业务 stub
    a.mov_imm(8, E.STUB_VA, sf=1)
    a.blr(8)
    a.orr_imm(8, 20, 0, sf=0)
    a.str_imm32(0, 19, 0)
    a.str_imm32(8, 19, 4)
    a.mov_imm(0, 0x8C10, sf=1)
    a.movk(0, 0x1CA5, 16, sf=1)
    a.movk(0, 1, 32, sf=1)
    a.dc_cvac(21)
    a.dsb_sy()
    a.ldp_off64(20, 19, 31, 0x20)
    a.ldr_imm64(21, 31, 0x10)
    a.ldp_post64(29, 30, 31, 0x30)
    a.br(0)
    code = a.finish()
    if len(code) > GLUE_CHAIN_MAX:
        raise SystemExit("chain glue %dB > %dB" % (len(code), GLUE_CHAIN_MAX))
    return code


# ---------------------------------------------------------------- eMMC 扇区
CP = None


def _cp():
    global CP
    if CP is None:
        path = os.path.join(ROOT, "20_固件数据_FIRMWARE", "分区06_压缩主程序_compress_pr.bin")
        if not os.path.exists(path):
            path = os.path.join(os.path.dirname(ROOT), "magiclumix",
                                "20_固件数据_FIRMWARE", "分区06_压缩主程序_compress_pr.bin")
        with open(path, "rb") as f:
            CP = f.read()
    return CP


def stock_tail() -> bytes:
    """stock 流尾 414 字节 + 98B FF gap（install-1 的桥接镜像）。"""
    cp = _cp()
    end = E.STOCK_DECLARED
    return cp[end - 414:end] + b"\xff" * 98


def build_install1() -> bytes:
    """install-1：镜像 = stock 流尾 + 98B FF（内容不变，只为把新尾部锚定进 FNV 链）。"""
    src = open(os.path.join(E.PAYLOAD_DIR, E.CONT_FILES[0]), "rb").read()
    out = bytearray(src)
    out[0x280:0x280 + 0x200] = stock_tail()
    struct.pack_into("<I", out, E.TAB_B_OFF + 3 * 4, E.fnv32(stock_tail()))
    return bytes(out)


def build_continuation(last_stage: bool) -> bytes:
    """install-6：256B writer + 新容器头 + 新流 + 99B FF gap + imgs 1532B。

    last_stage=False 生成"只到 install-4 扇区"的中间态（用于单步验证）。
    """
    cp = _cp()
    writer = open(os.path.join(E.PAYLOAD_DIR, "fw21-persistent-install-6.bin"), "rb").read()[:0x100]
    new_declared = E.STOCK_DECLARED + EXT_IN
    body = bytearray()
    body += struct.pack("<II", E.STOCK_OUT + EXT_OUT, new_declared)
    body += cp[:E.STOCK_DECLARED]
    body += b"\xff" * 98              # 同上：EXT 链
    imgs = build_deposit_chain(build_boot(), E.build_stub())
    body += imgs
    pad = (0x200 - (len(body) % 0x200)) % 0x200
    body += b"\xff" * pad
    return writer + bytes(body)


def build_install6(fname: str, imgs_chain: bytes) -> bytes:
    """install-6：vendor 256B writer + 新容器头 + stock 流 + FF 链间隙 + imgs（自动补到 512B 整）。

    imgs_chain 长度可任意（原 2072B；probe/chain 变体最多 4 个扇区）。
    """
    src = open(os.path.join(E.PAYLOAD_DIR, fname), "rb").read()
    out = bytearray(src)
    cp = _cp()
    new_declared = E.STOCK_DECLARED + EXT_IN
    body = bytearray()
    body += struct.pack("<II", E.STOCK_OUT + EXT_OUT, new_declared)
    body += cp[:E.STOCK_DECLARED]
    body += b"\xff" * 98              # EXT 链 98 字节 FF，第 99 个 FF 由 imgs[0]=0x00 终止
    body += imgs_chain
    pad = (0x200 - (len(body) % 0x200)) % 0x200
    body += b"\xff" * pad
    out[0x100:0x100 + len(body)] = body
    # 容器变长：文件尾必须恰好收在最后一个被改写的扇区
    end = 0x100 + len(body)
    if end > len(out):
        out += b"\xff" * (end - len(out))
    else:
        out = out[:end]
    return bytes(out), len(body)



# idx0..2 = 0x3ABB200/400/600 三个扇区在 install-1 之前的固定 FNV（由 eMMC 当前内容决定，
# 与我们的载荷无关，vendor 与自研一致）。它们既不参与校验（槽 7 是 0 终止）也不被改写。
SHARED_PREFIX = (0x1B640BA6, 0xF71A857E, 0x0D6627A3)


def _chain_tables(chunks, i, ff_fnv):
    """返回 (tabA[7], tabB[7])：BEFORE/AFTER 的扇区 FNV 链。

    idx3..6 对应 0x3ABB400/600/800/A00 四个扇区。
    BEFORE(i) = 前 i 个扇区已写（fnv(chunk)），其余仍为 FF。
    AFTER(i)  = 前 i+1 个扇区已写，其余仍为 FF。
    """
    tabA = [SHARED_PREFIX[j] for j in range(3)] + [0] * 4
    tabB = [SHARED_PREFIX[j] for j in range(3)] + [0] * 4
    # install-(i+1) 写的是第 (i-1) 个表槽（install-2 → slot0，install-3 → slot1 ...），
    # 所以进入 install-(i+1) 前已写的槽只有 0..i-2，AFTER 是 0..i-1。
    for j in range(4):
        tabA[3 + j] = E.fnv32(chunks[j]) if j < i - 1 else ff_fnv
        tabB[3 + j] = E.fnv32(chunks[j]) if j <= i - 1 else ff_fnv
    return tabA, tabB


def build_installers_chain(imgs_chain: bytes) -> Dict[str, bytes]:
    """install-1..4 用 imgs 前 2048B，install-6 承载完整 imgs。

    install-1 的 TAB_B 必须全零（vendor 语义：boot 时 0x3ABB400 尚未被写、
    install-1 只做桥接，校验阶段跳过），否则 install-2 会以 install-1 的
    残留值为 BEFORE 比对而必然失败。
    """
    chunks = [imgs_chain[i * 0x200:(i + 1) * 0x200] for i in range(4)]
    ff_fnv = E.fnv32(b"\xff" * 512)
    result: Dict[str, bytes] = {}
    # install-1
    src = open(os.path.join(E.PAYLOAD_DIR, E.CONT_FILES[0]), "rb").read()
    out1 = bytearray(src)
    out1[0x280:0x280 + 0x200] = chunks[0]
    struct.pack_into("<7I", out1, E.TAB_B_OFF, 0, 0, 0, 0, 0, 0, 0)
    result[E.CONT_FILES[0]] = bytes(out1)
    # install-1 只写 0x3ABB200（不在 tabA/B 覆盖的 0x3ABB400.. 范围），
    # 因此它的 after 状态四个扇区全是 FF —— install-2 的 BEFORE 就由 _chain_tables(i=1) 给出。
    for i in range(1, 4):
        fname = E.CONT_FILES[i]
        out = bytearray(open(os.path.join(E.PAYLOAD_DIR, fname), "rb").read())
        for j in range(4):
            val = E.fnv32(chunks[j]) if j < i else ff_fnv
            struct.pack_into("<I", out, E.TAB_A_OFF + (3 + j) * 4, val)
        struct.pack_into("<I", out, E.TAB_A_OFF + 7 * 4, 0)
        for j in range(4):
            val = E.fnv32(chunks[j]) if j <= i else ff_fnv
            struct.pack_into("<I", out, E.TAB_B_OFF + (3 + j) * 4, val)
        out[E.IMG_OFF:E.IMG_OFF + 0x200] = chunks[i]
        result[fname] = bytes(out)
    # install-6
    f6, _blen = build_install6("fw21-persistent-install-6.bin", imgs_chain)
    result["fw21-persistent-install-6.bin"] = f6
    return result


# ---------------------------------------------------------------- probe / chain 部署链
# 落地宽度：install-6 的容器从 eMMC 0x2CC0000 起连续写，容量上界是 install-1 的目标扇区 0x3ABB200。
# CONT_EMMC(0x3ABB400) 是 cp 文件坐标（= eMMC - 0x2CC0800），容器从 cp 偏移 CP_HDR 起，
# 因此 imgs 可用字节 = CONT_EMMC - CP_HDR - STOCK_DECLARED - 98 ≈ 44.9 MB（实际只需要 4 个扇区）。
INSTALL6_CAP_BYTES = (E.CONT_EMMC - E.CP_HDR) - E.STOCK_DECLARED - 98
CHAIN_MAX_IMGS = (INSTALL6_CAP_BYTES // 0x200) * 0x200   # imgs 落点必须 512B 整

# 端到端探针的 5 条锚点（stock 值，全部来自 data/patch_inventory.json 的权威 stock 字段）
PROBE_ANCHORS = [
    (0x11C99E7D0, 0x54FFFDA97100201F),   # S0b prores_sizegate_fmt9
    (0x11F0ED7F8, 0x1A80002152A81801),   # P09 prores_bank7_4k
    (0x10F9FEF20, 0x000000000004000B),   # P05 prores_fmt_slot
    (0x11E5B4000, 0x000000000009009A),   # scratch 菜单表首行（本载荷自己写的）
    (0x11C44BA70, 0x0000000000000153),   # P06 menu_ptr_builder（stock 指针）
]


def probe_playlist() -> bytes:
    """给 stub 读的探针清单：5 行 eq，全部写 stock 原值（幂等、零副作用）。"""
    return b"".join(("eq %x %016x" % (va, q)).encode() + b"\r"
                    for va, q in PROBE_ANCHORS)


def build_probe_stub() -> bytes:
    path = b"A:\\S9PROBE.TXT\x00"
    E_old = E.STUB_PATH
    try:
        E.STUB_PATH = path
        return E.build_stub()
    finally:
        E.STUB_PATH = E_old


def build_probe_imgs() -> bytes:
    """探针 imgs（= chain 布局的 deposit，保留旧名给 selftest 用）。"""
    return build_deposit_probe()


def _legacy_build_probe_imgs() -> bytes:
    imgs = bytearray(E.IMG_SIZE)
    imgs[0] = 0x00
    probe = build_probe_stub()
    stub = E.build_stub()
    imgs[E.K_STUB:E.K_STUB + len(probe)] = probe
    imgs[K_STUB2:K_STUB2 + len(stub)] = stub
    return bytes(imgs)


def _imgs_padded(n: int) -> int:
    """imgs 总长按 512B 向上取整（install-6 容器尾必须落在扇区边界）。"""
    return ((n + 0x1FF) // 0x200) * 0x200


def build_chain_glue_probe() -> bytes:
    """探针 glue（124B，标准 glue 的超集）：先跑探针 stub，再跑原 stub，最后交回原厂。

    与原厂语义逐条对齐（record 初始化 → blr stub → 写 record → x0=0x11CA58C10 → br x0）。
    """
    a = E.Asm64()
    a.mov_imm(20, 0x4250, sf=0)
    a.movk(20, 0x5339, 16, sf=0)          # w20 = 'S9RP'
    a.mov_imm(21, 0xAA00, sf=1)
    a.movk(21, 0x1E5A, 16, sf=1)
    a.movk(21, 1, 32, sf=1)               # x21 = 0x11E5AAA00
    a.mov_imm(19, 0xAA04, sf=1)
    a.movk(19, 0x1E5A, 16, sf=1)
    a.movk(19, 1, 32, sf=1)               # x19 = 0x11E5AAA04
    a.stp_pre64(29, 30, 31, -0x30)
    a.str_imm64(21, 31, 0x10)
    a.mov_imm(8, 0x210, sf=0)
    a.stur64(21, 19, -4)                  # [AAA00] = x21
    a.str_imm32(31, 19, 0)                # [AAA04] = 0
    a.str_imm32(31, 19, 4)                # [AAA08] = 0
    a.str_imm32(8, 19, 8)                 # [AAA0C] = 0x210
    a.dc_cvac(21)
    a.dsb_sy()
    # 1) 探针 stub（读 S9PROBE.TXT，5 条 stock 值）
    a.mov_imm(8, E.DEPOSIT_BASE + (E.K_STUB - 1), sf=1)
    a.blr(8)
    # 2) 业务 stub（读 S9AUTO.TXT；卡上没有就返回 -0xEEE1，无害）
    a.mov_imm(8, E.DEPOSIT_BASE + (K_STUB2 - 1), sf=1)
    a.blr(8)
    a.orr_imm(8, 20, 0, sf=0)             # w8 = 'S9RP'|1
    a.str_imm32(0, 19, 0)                 # [AAA04] = 业务 stub 返回值
    a.str_imm32(8, 19, 4)                 # [AAA08] = 0x53394251
    a.mov_imm(0, 0x8C10, sf=1)
    a.movk(0, 0x1CA5, 16, sf=1)
    a.movk(0, 1, 32, sf=1)                # x0 = 0x11CA58C10
    a.dc_cvac(21)
    a.dsb_sy()
    a.ldp_off64(20, 19, 31, 0x20)
    a.ldr_imm64(21, 31, 0x10)
    a.ldp_post64(29, 30, 31, 0x30)
    a.br(0)
    code = a.finish()
    if len(code) > GLUE_CHAIN_MAX:
        raise SystemExit("probe glue %dB > %dB" % (len(code), GLUE_CHAIN_MAX))
    return code


def build_deposit_probe() -> bytes:
    """chain 布局：terminator@0 / probe stub@305 / 原 stub@902 / 原 boot@1049 / glue@1585。"""
    imgs = bytearray(E.IMG_SIZE)
    imgs[0] = 0x00
    probe = build_probe_stub()
    stub = E.build_stub()
    boot = build_boot()                   # 默认读 A:\\S9KEEP.DAT（卡上没有 → -0xEEE1）
    imgs[E.K_STUB:E.K_STUB + len(probe)] = probe
    imgs[K_STUB2:K_STUB2 + len(stub)] = stub
    imgs[K_BOOT:K_BOOT + len(boot)] = boot
    glue = build_chain_glue_probe()
    assert len(glue) <= GLUE_CHAIN_MAX, len(glue)
    imgs[E.K_GLUE:E.K_GLUE + len(glue)] = glue
    return bytes(imgs)


def build_chain_installers(imgs: bytes) -> Dict[str, bytes]:
    """install-1..4 写 imgs 前 2048B（四个 512B 扇区），install-6 承载完整 imgs。"""
    chunks = [imgs[i * 0x200:(i + 1) * 0x200] for i in range(4)]
    ff_fnv = E.fnv32(b"\xff" * 512)
    result: Dict[str, bytes] = {}
    src1 = open(os.path.join(E.PAYLOAD_DIR, E.CONT_FILES[0]), "rb").read()
    out1 = bytearray(src1)
    out1[0x280:0x280 + 0x200] = chunks[0]
    struct.pack_into("<7I", out1, E.TAB_B_OFF, 0, 0, 0, 0, 0, 0, 0)
    result[E.CONT_FILES[0]] = bytes(out1)
    for i in range(1, 4):
        fname = E.CONT_FILES[i]
        out = bytearray(open(os.path.join(E.PAYLOAD_DIR, fname), "rb").read())
        tabA, tabB = _chain_tables(chunks, i, ff_fnv)
        struct.pack_into("<7I", out, E.TAB_A_OFF, *tabA)
        struct.pack_into("<I", out, E.TAB_A_OFF + 7 * 4, 0)
        struct.pack_into("<7I", out, E.TAB_B_OFF, *tabB)
        out[E.IMG_OFF:E.IMG_OFF + 0x200] = chunks[i]
        result[fname] = bytes(out)
    f6, blen = build_install6("fw21-persistent-install-6.bin", imgs)
    result["fw21-persistent-install-6.bin"] = f6
    return result


# ---------------------------------------------------------------- G5 闭环分阶段部署
# 阶段表（每一步都是"上一步验过才允许下一步"）：
#   P1 PROBE      探针版 chain（probe stub + 原 stub + boot + glue）→ 验证 eMMC 沉积通路
#   P2 SNAPSHOT   真 chain（boot + 业务 stub + chain glue）+ 卡上 S9KEEP.DAT 快照
#   P3 G5         拔卡 + 原厂 .UPD 刷写恢复测试（文档流程，无载荷可部署）
STAGE_PROBE = "p1_probe"
STAGE_SNAPSHOT = "p2_snapshot"

DIST_CLOSURE = os.path.join(ROOT, "dist_g5")


def _write(path: str, blob: bytes) -> str:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(blob)
    return "%s (%dB)" % (os.path.relpath(path, ROOT), len(blob))


def cmd_p1(a) -> int:
    """阶段 1：写探针 chain。install-6 容器 14661376B，install-2..5 各 1152B。"""
    imgs = build_deposit_probe()
    probe_txt = probe_playlist()
    installers = build_chain_installers(imgs)
    out = os.path.join(DIST_CLOSURE, STAGE_PROBE)
    written = []
    written.append(_write(os.path.join(out, "S9PROBE.TXT"), probe_txt))
    for name, blob in installers.items():
        written.append(_write(os.path.join(out, "emmc", name), blob))
    f6 = installers["fw21-persistent-install-6.bin"]
    print("== 阶段 P1：探针 chain ==")
    for w in written:
        print("  " + w)
    print("  imgs=%dB probe@k%d→%#x stub@k%d→%#x boot@k%d→%#x glue@k%d→%#x" % (
        len(imgs), E.K_STUB, E.DEPOSIT_BASE + E.K_STUB - 1,
        K_STUB2, E.DEPOSIT_BASE + K_STUB2 - 1,
        K_BOOT, E.DEPOSIT_BASE + K_BOOT - 1,
        E.K_GLUE, E.DEPOSIT_BASE + E.K_GLUE - 1))
    print("  install-6 容器 %dB 从 0x2CC0000 连续写入，覆盖到 %#x" % (
        len(f6), 0x2CC0000 + len(f6) - 1))
    print("  探针行数 %d（全部写 stock 原值，幂等零副作用）" % len(PROBE_ANCHORS))
    return 0


def cmd_p2(a) -> int:
    """阶段 2：真 chain（boot + 业务 stub）+ 卡上快照。"""
    records = collect_records(a.preset)
    keep = build_keep_file(records)
    boot = build_boot()
    stub = E.build_stub()
    imgs = build_deposit_chain(boot, stub)
    installers = build_installers_chain(imgs)
    out = os.path.join(DIST_CLOSURE, STAGE_SNAPSHOT)
    written = []
    written.append(_write(os.path.join(out, KEEP_NAME), keep))
    written.append(_write(os.path.join(out, "S9PROBE.TXT"), probe_playlist()))
    for name, blob in installers.items():
        written.append(_write(os.path.join(out, "emmc", name), blob))
    print("== 阶段 P2：真 chain + 快照 ==")
    for w in written:
        print("  " + w)
    print("  records=%d keep=%dB boot=%dB stub=%dB imgs=%dB" % (
        len(records), len(keep), len(boot), len(stub), len(imgs)))
    print("  注意：P2 的 boot 段会先重放 S9KEEP.DAT，再跑业务 stub；"
          "卡上必须同时有 S9KEEP.DAT 与 S9AUTO.TXT（或 S9AUTO.TXT 缺省 → stub 返回 -0xEEE1，无害）。")
    return 0


def cmd_g5(a) -> int:
    """打印 G5 闭环（拔卡 + 原厂 .UPD）的判定清单，不写任何字节。"""
    print("== G5 判定：拔卡 + 原厂 .UPD 能否覆盖载荷态 ==")
    print("  判定通过条件（全部满足才算 G5 成立）：")
    print("   1) 官方 .UPD 被相机接受（不再报 Bad magic / 版本过低）")
    print("   2) 刷写完成并自动重启，开机进正常 UI")
    print("   3) 串口/服务模式下 dq 0x2CC0000 的 u32@0 == 0x022742D0（stock 输出长度）")
    print("   4) dq 0x2CC0004 的 u32@4 == 0x00DFAB9E（stock declared）")
    print("   5) dq 0x308DC00 处的 qword[0x35F] 回到 0x94033236 0x946D310F 之外的 stock bl")
    print("   6) 拔卡开机后补丁不生效（说明 boot 段已消失）")
    print("  任一不满足 = G5 不成立 ⇒ 载荷态不可用官方包恢复，必须走串口回写 7 个扇区。")
    return 0


def cmd_stage(a) -> int:
    """把某阶段的文件平铺到 --to 目录（默认 D:/DSH/work/s9g5），方便直接拷卡。"""
    import shutil
    src = os.path.join(DIST_CLOSURE, a.stage)
    if not os.path.isdir(src):
        raise SystemExit("阶段目录不存在：%s（先跑 %s）" % (src, a.stage))
    dst = a.to or os.path.join("D:" + os.sep, "DSH", "work", "s9g5")
    os.makedirs(dst, exist_ok=True)
    n = 0
    for root, _dirs, files in os.walk(src):
        for f in files:
            s = os.path.join(root, f)
            d = os.path.join(dst, os.path.relpath(s, src))
            os.makedirs(os.path.dirname(d), exist_ok=True)
            shutil.copyfile(s, d)
            n += 1
    print("已平铺 %d 个文件到 %s" % (n, dst))
    return 0


# ---------------------------------------------------------------- eMMC 扇区读写（备份/回滚）
# 相机 shell 没有 emmc_read/write 命令，只有固件函数。所以备份与回滚都靠
# "把一个小 ARM64 桩送上 RAM 再 call 它"——和 install-N 用的是同一对原厂 API：
#   emmc_read  = 0x11CB45340(offset, buf, len)
#   emmc_write = 0x11CB45060(src, offset, len)
# s9direct.py 已有 RAM 写入与 call 能力，这里只提供扇区清单与期望值。
EMMC_SECTORS = [
    (0x2CC0000, "分区06 容器头（u32@0 = 输出长度，u32@4 = declared）"),
    (0x3ABB200, "install-1 镜像（stock 流尾 + 98B FF）"),
    (0x3ABB400, "install-2 镜像（imgs[0..1]）"),
    (0x3ABB600, "install-3 镜像（imgs[0..2]）"),
    (0x3ABB800, "install-4 镜像（imgs[0..3]）"),
    (0x3ABBA00, "install-5 镜像（vendor imgs[0..4]，自研版保留原样）"),
    (0x308DC00, "Startup call（0x11CA5E4C4 的 bl 目标）"),
]


def cmd_sectors(a) -> int:
    """打印 7 个扇区的回滚清单与判定期望值。"""
    print("== eMMC 回滚扇区（真机备份/回写用）==")
    for off, note in EMMC_SECTORS:
        print("  %#010x  %s" % (off, note))
    print()
    print("  stock 期望值（G5 判定用）：")
    print("    %#010x u32@0 = %#010x" % (0x2CC0000, E.STOCK_OUT))
    print("    %#010x u32@4 = %#010x" % (0x2CC0000, E.STOCK_DECLARED))
    print("    %#010x  含 stock bl（非 0x946D310F 指向 0x11E5AA900）" % 0x308DC00)
    print()
    print("  自研载荷态（装完 P2 后）：")
    print("    %#010x u32@0 = %#010x" % (0x2CC0000, E.STOCK_OUT + 0x770))
    print("    %#010x u32@4 = %#010x" % (0x2CC0000, E.STOCK_DECLARED + 0x777))
    print("    %#010x  bl 0x11E5AA900（glue 入口）" % 0x308DC00)
    return 0


def cmd_backup(a) -> int:
    """生成扇区备份/回写的 ARM64 桩源码与清单（离线，不碰相机）。

    相机 shell 里没有 emmc_read/write 命令，必须 call 固件函数；这里生成
    两段可注入的 ARM64 机器码十六进制，配合 s9direct.py 的 RAM 写入 + call
    使用（与 install-N 的 writer 同一套路）。
    """
    out = os.path.join(ROOT, "dist_g5", "rollback")
    os.makedirs(out, exist_ok=True)
    lines = []
    lines.append("# eMMC 扇区备份 / 回滚桩（ARM64，call 方式注入）")
    lines.append("# emmc_read  = 0x11CB45340(offset, buf, len)")
    lines.append("# emmc_write = 0x11CB45060(src, offset, len)")
    lines.append("# 缓冲约定：0x11E5AB400（baseline 读入区，BUF_MAX=0xB000）")
    lines.append("# 注意：汇编里 mov xN,#imm 只能表达非负 16 位；跨多档必须 movz+movk，")
    lines.append("#       否则低 16 位为负的值会被汇编器当成 MOVN 或直接报错。")
    lines.append("")
    lines.append("## 基准：先 movz+movk 把 BUF_VA 落进 x19（桩入口自查）")
    lines.append("  movz x19, #0xB400, lsl 0")
    lines.append("  movk x19, #0x1E5A, lsl 16")
    lines.append("  movk x19, #0x1, lsl 32   ; x19 = 0x11E5AB400")
    lines.append("")
    lines.append("## 备份：读 7 个扇区到 0x11E5AB400 起（每扇区 512B，共 3584B）")
    for i, (off, _n) in enumerate(EMMC_SECTORS):
        lines.append("  # sector %d  0x%08x -> buf+%#x" % (i, off, i * 0x200))
        lines.append("  movz x0, #%d           ; offset = 0x%x" % (off & 0xFFFF, off))
        lines.append("  movk x0, #%d, lsl 16" % ((off >> 16) & 0xFFFF))
        if off >> 32:
            lines.append("  movk x0, #%d, lsl 32" % ((off >> 32) & 0xFFFF))
        lines.append("  add x1, x19, #%d       ; buf = 0x11E5AB400 + %#x" % (i * 0x200, i * 0x200))
        lines.append("  mov x2, #0x200")
        lines.append("  bl 0x11CB45340")
    lines.append("")
    lines.append("## 回写：把 buf 中的 7 扇区写回原位（顺序反过来更安全）")
    for i in reversed(range(len(EMMC_SECTORS))):
        off, _n = EMMC_SECTORS[i]
        lines.append("  # sector %d  0x%08x <- buf+%#x" % (i, off, i * 0x200))
        lines.append("  add x0, x19, #%d" % (i * 0x200))
        lines.append("  movz x1, #%d" % (off & 0xFFFF))
        lines.append("  movk x1, #%d, lsl 16" % ((off >> 16) & 0xFFFF))
        if off >> 32:
            lines.append("  movk x1, #%d, lsl 32" % ((off >> 32) & 0xFFFF))
        lines.append("  mov x2, #0x200")
        lines.append("  bl 0x11CB45060")
    text = "\n".join(lines) + "\n"
    p = os.path.join(out, "sector_plan.txt")
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)
    print("已写出 %s" % os.path.relpath(p, ROOT))
    print(text)
    return 0


# ---------------------------------------------------------------- CLI
DIST = os.path.join(ROOT, "dist_keep")


def cmd_build(a):
    import mls9txt
    records = collect_records(a.preset)
    keep = build_keep_file(records)
    boot = build_boot()
    stub = E.build_stub()
    imgs = build_deposit_chain(boot, stub)
    os.makedirs(DIST, exist_ok=True)
    with open(os.path.join(DIST, KEEP_NAME), "wb") as f:
        f.write(keep)
    with open(os.path.join(DIST, "bootdeposit.bin"), "wb") as f:
        f.write(imgs)
    installers = build_installers_chain(imgs)
    emmc_dir = os.path.join(DIST, "emmc")
    os.makedirs(emmc_dir, exist_ok=True)
    for name, blob in installers.items():
        with open(os.path.join(emmc_dir, name), "wb") as f:
            f.write(blob)
    # 文本版（先用串口验证快照内容）
    scr = mls9txt.Script("S9KEEP", "keep snapshot replay")
    scr.echo("KEEP-BEGIN")
    for va, val in records:
        scr.raw("ed %08x %08x" % (va, val))
    scr.echo("KEEP-END")
    with open(os.path.join(DIST, "S9KEEP.TXT"), "wb") as f:
        f.write(scr.text())
    print("dist_keep/")
    print("  %-14s %6d B  %d records" % (KEEP_NAME, len(keep), len(records)))
    print("  %-14s %6d B" % ("bootdeposit.bin", len(imgs)))
    print("  %-14s %6d B  %d lines" % ("S9KEEP.TXT", len(scr.text()), len(scr)))
    print("  emmc/ %d files" % len(installers))
    print("  boot 段 %d B @ imgs k=%d -> RAM 0x%09x" % (len(boot), K_BOOT, E.DEPOSIT_BASE + K_BOOT - 1))
    print("  chain glue %d B @ imgs k=%d -> RAM 0x%09x"
          % (len(build_chain_glue()), GLUE_CHAIN_OFF, E.STUB_VA + 0x500))
    print("  install-1..4 各 1152B + install-6 %dB"
          % len(open(os.path.join(emmc_dir, "fw21-persistent-install-6.bin"), "rb").read()))


def cmd_verify(a):
    records = collect_records(a.preset)
    path = os.path.join(DIST, KEEP_NAME)
    data = open(path, "rb").read()
    got = [((0x100000000 if False else 0) | va, val) for va, val in parse_keep_file(data)]
    assert len(got) == len(records), "count %d != %d" % (len(got), len(records))
    diff = 0
    for (va, val), (gva, gval) in zip(records, got):
        if (va & 0xFFFFFFFF) != (gva & 0xFFFFFFFF) or val != gval:
            diff += 1
    print("verify: %d records, %d mismatch, %d bytes" % (len(got), diff, len(data)))
    if diff:
        raise SystemExit(1)


def cmd_selftest(a):
    """unicorn 仿真 boot 段：假 read_file 提供快照，检查写入与返回值。"""
    from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_LITTLE_ENDIAN, UC_HOOK_MEM_INVALID
    from unicorn.arm64_const import (UC_ARM64_REG_PC, UC_ARM64_REG_SP,
                                     UC_ARM64_REG_X0, UC_ARM64_REG_X30,
                                   UC_ARM64_REG_X3, UC_ARM64_REG_X4,
                                   UC_ARM64_REG_X7, UC_ARM64_REG_X24,
                                   UC_ARM64_REG_X16)

    records = [(0x11C784410, 0x5280A000), (0x11C784414, 0xB9000040),
               (0x0F830000, 0xDEADBEEF)]      # 第三条应被 EEPROM 护栏拦下
    keep = build_keep_file(records)
    boot = build_boot()

    BOOT_VA = E.DEPOSIT_BASE + (K_BOOT - 1)
    BUF = E.BUF_VA
    mu = Uc(UC_ARCH_ARM64, UC_MODE_LITTLE_ENDIAN)
    mu.mem_map(0x11E5A0000, 0x20000)
    mu.mem_map(0x11CB24000, 0x2000)     # read_file 假体（含 0x11CB25000 返回陷阱）
    mu.mem_map(0x11C339000, 0x1000)     # ic iallu 假体
    mu.mem_map(0x11C784000, 0x1000)     # 目标 0x11C784410 所在页
    mu.mem_map(0x0F830000, 0x1000)      # EEPROM 区（护栏命中点，未映射=未写入）
    mu.mem_map(0x100000, 0x100000)      # 栈
    mu.mem_write(BOOT_VA, boot)
    mu.mem_write(BUF, keep)

    path_seen = {}

    def fake_readfile(uc, address, size, user_data):
        x0 = uc.reg_read(UC_ARM64_REG_X0)
        raw = uc.mem_read(x0, 64)
        path_seen["path"] = bytes(raw).split(b"\x00")[0]
        # 真机 read_file 的返回值写在 x0（64 位），必须整体覆盖，否则高 32 位残留
        uc.reg_write(UC_ARM64_REG_X0, len(keep))

    def fake_icallu(uc):
        pass

    from unicorn import UC_HOOK_CODE
    mu.hook_add(UC_HOOK_CODE, fake_readfile,
                begin=0x11CB246A0, end=0x11CB246A4)
    mu.mem_write(0x11CB246A0, struct.pack("<I", 0xD65F03C0))
    mu.mem_write(0x11C339188, struct.pack("<I", 0xD65F03C0))
    mu.mem_write(E.IC_IALLU, struct.pack("<I", 0xD65F03C0))

    mu.reg_write(UC_ARM64_REG_SP, 0x180000)
    mu.reg_write(UC_ARM64_REG_X30, 0x11CB25000)
    mu.mem_write(0x11CB25000, struct.pack("<I", 0xD503201F))

    ok = True
    try:
        mu.emu_start(BOOT_VA, 0x11CB25000, count=100000)
    except Exception as e:
        print("emu error:", e)
        ok = False
    w1 = struct.unpack("<I", mu.mem_read(0x11C784410, 4))[0]
    w2 = struct.unpack("<I", mu.mem_read(0x11C784414, 4))[0]
    w3 = struct.unpack("<I", mu.mem_read(0x0F830000, 4))[0]
    guard_written = (w3 == 0xDEADBEEF)   # 页面已映射，只能靠内容判断是否真写过
    ret = mu.reg_read(UC_ARM64_REG_X0) & 0xFFFFFFFF
    # 护栏命中时 boot 段立即返回 -0xEE01 并中止，前两条已落盘
    expect_ret = (-0xEE01) & 0xFFFFFFFF
    print("path        =", path_seen.get("path"))
    print("0x11C784410 = %#010x (expect 0x5280a000)" % w1)
    print("0x11C784414 = %#010x (expect 0xb9000040)" % w2)
    print("0x0F830000  = %#010x guard_written=%s (expect False：被拦下不写)" % (w3, guard_written))
    print("ret         = %#010x (expect %#010x = GUARD)" % (ret, expect_ret))
    ok = (ok and w1 == 0x5280A000 and w2 == 0xB9000040
          and not guard_written and ret == expect_ret)
    print("--- 第 6 段：chain glue → boot → stub 端到端 ---")
    ok = _selftest_chain() and ok
    ok = _selftest_chain_tables() and ok
    print("SELFTEST", "PASS" if ok else "FAIL")
    if not ok:
        raise SystemExit(1)



def _selftest_chain_tables():
    """第 7 段：install-1..4 的 FNV 链语义（设备真实执行顺序）。

    设备顺序：install-1 写 0x3ABB200（不在表槽）→ install-2 写 0x3ABB400(slot0)
    → install-3 写 0x3ABB600(slot1) → install-4 写 0x3ABB800(slot2)。
    因此 install-(i+1) 的 BEFORE = slot 0..i-2 已写、其余 FF；
    AFTER = slot 0..i-1 已写。写错这一步真机会在写之前就中止，不会变砖但会白跑。
    """
    ff = E.fnv32(b"\xff" * 512)
    ok = True
    for label, imgs in (("probe", build_deposit_probe()),
                        ("snapshot", build_deposit_chain(build_boot(),
                                                          E.build_stub()))):
        inst = build_chain_installers(imgs)
        chunks = [imgs[i * 0x200:(i + 1) * 0x200] for i in range(4)]
        fnv = [E.fnv32(c) for c in chunks]
        f1 = inst[E.CONT_FILES[0]]
        # install-1 是桥接步：写 0x3ABB200，tabB 必须全零（否则 install-2 必然失配）
        good = all(v == 0 for v in struct.unpack_from("<7I", f1, E.TAB_B_OFF))
        slots = [ff] * 4
        for i in range(1, 4):
            f = inst[E.CONT_FILES[i]]
            A = struct.unpack_from("<8I", f, E.TAB_A_OFF)
            B = struct.unpack_from("<7I", f, E.TAB_B_OFF)
            good &= (list(A[3:7]) == slots)
            slots[i - 1] = fnv[i - 1]
            good &= (list(B[3:7]) == slots)
            good &= (f[E.IMG_OFF:E.IMG_OFF + 0x200] == chunks[i])
        print("  [chain-tables %s] %s" % (label, "OK" if good else "MISMATCH"))
        ok &= good
    return ok


GLUE_VA = E.DEPOSIT_BASE + (E.K_GLUE - 1)   # chain glue 的 RAM 落点（硬约束 0x11E5AA900）


def _selftest_chain():
    """第 6 段：chain glue → boot 段 → 原 stub 端到端仿真。

    这一段专门回归 callee-saved 寄存器污染问题：
      * boot 段若污染 x29/x30 → LR 被覆盖，回不到 glue（死循环/跑飞）
      * boot 段若污染 x19 → glue 写 record 落到错误地址
      * boot 段若污染 x20 → glue 的 'S9RP' 常量丢失，AAA08 退化成 0x1
    断言：record 四个字全部正确 + 业务补丁落盘 + 最终跳 0x11CA58C10。
    """
    from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_LITTLE_ENDIAN
    from unicorn.arm64_const import (UC_ARM64_REG_SP, UC_ARM64_REG_PC,
                                     UC_ARM64_REG_X0)

    imgs = build_deposit_chain(build_boot(), E.build_stub())
    keep = build_keep_file([(0x11C784410, 0x5280A000),
                            (0x11C784414, 0xB9000040)])
    HANDOFF = 0x11CA58C10            # glue 尾部的原厂交接点
    mu = Uc(UC_ARCH_ARM64, UC_MODE_LITTLE_ENDIAN)
    for base, size in ((0x11E5A0000, 0x20000), (0x11CB24000, 0x2000),
                       (0x11C339000, 0x1000), (0x11C784000, 0x1000),
                       (0x0F830000, 0x1000), (0x11CA58000, 0x2000),
                       (0x100000, 0x100000)):
        mu.mem_map(base, size)
    # 模拟 EXT clamp 复制：imgs[1:] → RAM 从 DEPOSIT_BASE 开始
    mu.mem_write(E.DEPOSIT_BASE, imgs[1:])
    mu.mem_write(E.BUF_VA, keep)
    mu.reg_write(UC_ARM64_REG_SP, 0x180000)
    # 两个被调函数都用 ret 假体；ic iallu 的 x30 由 boot 段自己保存/恢复
    mu.mem_write(E.READ_FILE, struct.pack("<I", 0xD65F03C0))
    mu.mem_write(E.IC_IALLU, struct.pack("<I", 0xD65F03C0))
    mu.mem_write(HANDOFF, struct.pack("<I", 0xD65F03C0))

    def hook_readfile(uc, address, size, user_data):
        uc.reg_write(UC_ARM64_REG_X0, len(keep))

    from unicorn import UC_HOOK_CODE
    mu.hook_add(UC_HOOK_CODE, hook_readfile,
                begin=E.READ_FILE, end=E.READ_FILE + 4)

    halted = {"pc": 0}
    try:
        mu.emu_start(GLUE_VA, HANDOFF, count=400000)
        halted["pc"] = mu.reg_read(UC_ARM64_REG_PC)
    except Exception as e:
        print("  chain emu error:", e)
    a_aaa00, a_aaa04, a_aaa08, a_aaa0c = struct.unpack(
        "<IIII", mu.mem_read(0x11E5AAA00, 16))
    t1 = struct.unpack("<I", mu.mem_read(0x11C784410, 4))[0]
    t2 = struct.unpack("<I", mu.mem_read(0x11C784414, 4))[0]
    checks = [
        ("最终跳到原厂交接点", halted["pc"] == HANDOFF,
         "%#x" % halted["pc"]),
        ("record[AAA00] = 0x11E5AAA00", a_aaa00 == 0x1E5AAA00,
         "%#x" % a_aaa00),
        ("record[AAA04] = w0(0)", a_aaa04 == 0, "%#x" % a_aaa04),
        ("record[AAA08] = 'S9RP'|1", a_aaa08 == 0x53394251, "%#x" % a_aaa08),
        ("record[AAA0C] = 0x210", a_aaa0c == 0x210, "%#x" % a_aaa0c),
        ("补丁 1 落盘", t1 == 0x5280A000, "%#x" % t1),
        ("补丁 2 落盘", t2 == 0xB9000040, "%#x" % t2),
    ]
    ok = True
    for name, passed, got in checks:
        print("  [%s] %-26s got=%s" % ("PASS" if passed else "FAIL", name, got))
        ok = ok and passed
    return ok


def cmd_txt(a):
    print("S9KEEP.TXT 已由 build 生成:", os.path.join(DIST, "S9KEEP.TXT"))


def main():
    ap = argparse.ArgumentParser(description="S9 长效保持：快照 + boot 回放 + eMMC 沉积")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("build", cmd_build), ("verify", cmd_verify),
                     ("selftest", cmd_selftest), ("txt", cmd_txt),
                     ("p1", cmd_p1), ("p2", cmd_p2), ("g5", cmd_g5),
                     ("sectors", cmd_sectors), ("backup", cmd_backup)):
        p = sub.add_parser(name)
        p.add_argument("--preset", default="daily",
                       choices=["daily", "s0b", "menu", "nr0"])
        p.set_defaults(func=fn)
    st = sub.add_parser("stage")
    st.add_argument("--stage", default=STAGE_PROBE,
                    choices=[STAGE_PROBE, STAGE_SNAPSHOT])
    st.add_argument("--to", default=None)
    st.set_defaults(func=cmd_stage)
    a = ap.parse_args()
    a.func(a)


if __name__ == "__main__":
    main()

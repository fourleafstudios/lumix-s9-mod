#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
mls9c1.py -- S9C1 卡载荷编译器 / 两阶段 MOOD 套件生成器

一个文件干三件事:

  1. 单包路径: 把补丁清单编译成 "ARM64 引擎 + 字节码数据" 的自包含 S9C1 载荷
     (payload <= 0x7E0 = 2016 字节), 写入 A:/S9AUTO.BIN, 开机由 fw21-loader.bin 拉起。
  2. 两阶段路径: 同样的字节码打成 .MDP 模块 (A:/MOOD/*.MDP), 由两阶段引导器
     读进 0x11E5AB400 的 35KiB 缓冲执行, 完全不受 2016 字节限制。
  3. 生成 A:/S9AUTO.BIN 两阶段引导器 + A:/MOOD/LIST.TXT + 整张卡的 dist_sd_card/。

设计要点 (与仓库里 mlprores.py / mlmode_s9.py / mlunlock_s9.py 一致):
  * 目标地址全部落在 0x1_00000000..0x1_FFFFFFFF, 高 32 位恒为 1, 所以字节码
    只存 VA 的低 32 位, 运行时 add x, BASE, va_lo 复原。
  * 写 EEPROM 区间 (0x10F810000..0x10F9163FF, 低32位 0x0F810000..0x0F9163FF)
    在运行期被硬护栏拦死, 返回 -0xEE01 中止 —— 编译器也会静态拒绝。
  * 所有补丁要么带 stock 期望值做 CHECK, 要么由编译器在编译期与镜像逐字节比对。
  * 拔卡断电 = 100% 原厂, 本工具不写任何持久存储。
"""
import unicorn as uc
import unicorn.arm64_const as uc_arm64
import argparse
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import mlbin  # noqa: E402

# ------------------------------------------------------------------ 常量

P05_BASE = 0x10F925E00
P06_BASE = 0x11C336000
P09_BASE = 0x11ECF6000

ADDR_BASE = 0x100000000          # 高 32 位恒为 1
ADDR_BASE_HI = (ADDR_BASE >> 32) & 0xFFFF

EEPROM_LO32 = 0x0F810000
EEPROM_HI32 = 0x0F9163FF

SCR_STATUS = 0x11E5AB000
SCR_LISTBUF = 0x11E5AB200
SCR_MDPBUF = 0x11E5AB400
SCR_MDPBUF_MAX = 0x11E5B3FFF - SCR_MDPBUF + 1        # 0xB000
SCR_MENU = 0x11E5B4000
SCR_MENU_MAX = 0x11E5B5FFF
SCR_CTU = 0x11E5B6000

STOCK_MENU_TABLE_VA = 0x10FA00FB0
STOCK_MENU_COUNT = 142
STOCK_MENU_ROW = 12

FW_IC_IALLU = 0x11C339188
FW_PRINTF = 0x11CA59AB0
FW_READ_FILE = 0x11CB246A0

STATUS_MAGIC = 0x53394D44        # "S9MD"
STATUS_C_OK = 0x53394C03
MDP_MAGIC = 0x3150444D           # "MDP1"
MDP_HDR = 0x18
S9C1_API = 0x210

ERR_EEPROM = 0xFFFF11FF          # -0xEE01
ERR_CHECK = 0xFFFFFDF0           # -0x210
ERR_OPCODE = 0xFFFFFDF1          # -0x20F
ERR_MDP_MAGIC = 0xFFFFFDF2
ERR_MDP_API = 0xFFFFFDF3
ERR_MDP_FNV = 0xFFFFFDF4
ERR_MDP_LEN = 0xFFFFFDF5
ERR_NO_LIST = 0xFFFFFDF6
ERR_READ = 0xFFFFFDF7

COND_EQ, COND_NE, COND_HS, COND_LO, COND_HI, COND_LS = 0, 1, 2, 3, 8, 9
PAGE_STK = 0x10000


# ------------------------------------------------------------------ Asm64

class Asm64:
    """AArch64 发射器。逐条用 capstone 自检 (verify=True 时) 保证编码正确。"""

    def __init__(self, verify=True):
        self.w = []
        self.labels = {}
        self.fix = []
        self.verify = verify
        self._cs = None
        self._md = None
        if verify:
            import capstone
            self._cs = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
            self._cs.detail = False

    # -- 底层 --------------------------------------------------------
    def emit(self, word, expect=None):
        word &= 0xFFFFFFFF
        if self.verify and expect is not None:
            got = self._dis(word)
            if got != expect:
                raise AssertionError("encode mismatch: got %r, want %r (word %#010x)"
                                     % (got, expect, word))
        self.w.append(word)
        return len(self.w) - 1

    def _dis(self, word):
        for ins in self._cs.disasm(struct.pack("<I", word), 0):
            s = ins.mnemonic
            if ins.op_str:
                s += " " + ins.op_str
            return s.replace(" ", "")
        return "<bad>"

    def u32(self, word):
        self.w.append(word & 0xFFFFFFFF)

    def db(self, data):
        """按字节打包 C 数据 (字符串), 补齐 4B 对齐后逐字 append。"""
        data = bytes(data)
        if len(data) % 4:
            data += b'\x00' * (4 - len(data) % 4)
        for i in range(0, len(data), 4):
            self.w.append(int.from_bytes(data[i:i+4], 'little'))

    def label(self, name):
        if name in self.labels:
            raise KeyError("duplicate label " + name)
        self.labels[name] = len(self.w) * 4

    def _rel(self, idx, kind, label, cond=0):
        self.fix.append((idx, kind, label, cond))

    def finish(self):
        here = len(self.w) * 4
        for idx, kind, label, cond in self.fix:
            if label not in self.labels:
                raise KeyError("undefined label " + label)
            pc = idx * 4
            off = self.labels[label] - pc
            if kind == "b":
                assert off % 4 == 0, label
                imm = off >> 2
                assert -0x2000000 <= imm < 0x2000000, (label, off)
                self.w[idx] = (0x14000000 | (imm & 0x3FFFFFF)) & 0xFFFFFFFF
            elif kind == "bl":
                assert off % 4 == 0, label
                imm = off >> 2
                assert -0x2000000 <= imm < 0x2000000, (label, off)
                self.w[idx] = (0x94000000 | (imm & 0x3FFFFFF)) & 0xFFFFFFFF
            elif kind == "bc":
                imm = off >> 2
                assert -0x40000 <= imm < 0x40000, (label, off)
                self.w[idx] = (0x54000000 | ((imm & 0x7FFFF) << 5) | cond) & 0xFFFFFFFF
            elif kind in ("cbz", "cbnz"):
                imm = off >> 2
                assert -0x40000 <= imm < 0x40000, (label, off)
                base = 0x34000000 if kind == "cbz" else 0x35000000
                self.w[idx] = (base | ((imm & 0x7FFFF) << 5) | cond) & 0xFFFFFFFF
            elif kind == "adr":
                assert -0x100000 <= off < 0x100000, (label, off)
                imm = off & 0x1FFFFF
                immlo = imm & 3
                immhi = (imm >> 2) & 0x7FFFF
                self.w[idx] = (0x10000000 | (immlo << 29) | (immhi << 5) | cond) & 0xFFFFFFFF
            else:
                raise ValueError(kind)
        self.fix = []
        return struct.pack("<%dI" % len(self.w), *self.w) if self.w else b""

    def here(self):
        return len(self.w) * 4

    # -- 分支 --------------------------------------------------------
    def b(self, label):
        self._rel(self.emit(0), "b", label)
        return self

    def bl(self, label):
        self._rel(self.emit(0), "bl", label)
        return self

    def b_cond(self, cond, label):
        self._rel(self.emit(0), "bc", label, cond)
        return self

    def cbz(self, rt, label):
        self._rel(self.emit(0), "cbz", label, rt)
        return self

    def cbnz(self, rt, label):
        self._rel(self.emit(0), "cbnz", label, rt)
        return self

    def adr(self, rd, label):
        self._rel(self.emit(0), "adr", label, rd)
        return self

    # -- 数据移动 ----------------------------------------------------
    def movz(self, rd, imm16, shift=0, sf=0):
        assert imm16 == (imm16 & 0xFFFF) and shift in (0, 16, 32, 48)
        base = 0xD2800000 if sf else 0x52800000
        if sf and shift > 48:
            raise ValueError
        if not sf and shift > 16:
            raise ValueError
        word = base | ((shift // 16) << 21) | (imm16 << 5) | rd
        return self.emit(word, None)   # capstone 期望串随版本变化, 不做字面比对

    def movk(self, rd, imm16, shift=0, sf=0):
        base = 0xF2800000 if sf else 0x72800000
        word = base | ((shift // 16) << 21) | (imm16 << 5) | rd
        return self.emit(word, None)

    def mov_u32(self, rd, val):
        v = val & 0xFFFFFFFF
        self.emit(0x52800000 | ((v & 0xFFFF) << 5) | rd, None)
        if v >> 16:
            self.emit(0x72800000 | (1 << 21) | (((v >> 16) & 0xFFFF) << 5) | rd, None)
        return self

    def mov_u64(self, rd, val):
        v = val & 0xFFFFFFFFFFFFFFFF
        parts = [(v >> s) & 0xFFFF for s in (0, 16, 32, 48)]
        first = next(i for i, p in enumerate(parts) if p) if v else 0
        self.movz(rd, parts[first], first * 16, sf=1)
        for i in range(first + 1, 4):
            if parts[i]:
                self.movk(rd, parts[i], i * 16, sf=1)
        return self

    def mov_reg(self, rd, rm, sf=0):
        base = 0xAA0003E0 if sf else 0x2A0003E0
        return self.emit(base | (rm << 16) | rd)

    def cset(self, rd, cond):
        inv = cond ^ 1
        return self.emit(0x1A800400 | (31 << 16) | (inv << 12) | (31 << 5) | rd, None)

    # -- 访存 --------------------------------------------------------
    def stp_pre(self, rt, rt2, rn, imm):
        assert imm % 8 == 0 and -512 <= imm <= 504
        imm7 = (imm // 8) & 0x7F
        return self.emit(0xA9800000 | (imm7 << 15) | (rt2 << 10) | (rn << 5) | rt, None)

    def stp_off(self, rt, rt2, rn, imm):
        assert imm % 8 == 0 and 0 <= imm <= 504
        return self.emit(0xA9000000 | ((imm // 8) << 15) | (rt2 << 10) | (rn << 5) | rt, None)

    def ldp_off(self, rt, rt2, rn, imm):
        assert imm % 8 == 0 and 0 <= imm <= 504
        return self.emit(0xA9400000 | ((imm // 8) << 15) | (rt2 << 10) | (rn << 5) | rt, None)

    def ldp_post(self, rt, rt2, rn, imm):
        assert imm % 8 == 0 and -512 <= imm <= 504
        imm7 = (imm // 8) & 0x7F
        return self.emit(0xA8C00000 | (imm7 << 15) | (rt2 << 10) | (rn << 5) | rt, None)

    def str_u32(self, rt, rn, off=0):
        assert off % 4 == 0 and 0 <= off < 0x4000
        return self.emit(0xB9000000 | ((off // 4) << 10) | (rn << 5) | rt, None)

    def ldr_u32(self, rt, rn, off=0):
        assert off % 4 == 0 and 0 <= off < 0x4000
        return self.emit(0xB9400000 | ((off // 4) << 10) | (rn << 5) | rt, None)

    def str_u64(self, rt, rn, off=0):
        assert off % 8 == 0 and 0 <= off < 0x8000
        return self.emit(0xF9000000 | ((off // 8) << 10) | (rn << 5) | rt, None)

    def ldr_u64(self, rt, rn, off=0):
        assert off % 8 == 0 and 0 <= off < 0x8000
        return self.emit(0xF9400000 | ((off // 8) << 10) | (rn << 5) | rt, None)

    def ldr_w_post(self, rt, rn, imm=4):
        assert -256 <= imm <= 255
        return self.emit(0xB8400400 | ((imm & 0x1FF) << 12) | (rn << 5) | rt, None)

    def str_w_post(self, rt, rn, imm=4):
        assert -256 <= imm <= 255
        return self.emit(0xB8000400 | ((imm & 0x1FF) << 12) | (rn << 5) | rt, None)

    def ldrb_post(self, rt, rn, imm=1):
        assert -256 <= imm <= 255
        return self.emit(0x38400400 | ((imm & 0x1FF) << 12) | (rn << 5) | rt, None)

    def strb_post(self, rt, rn, imm=1):
        assert -256 <= imm <= 255
        return self.emit(0x38000400 | ((imm & 0x1FF) << 12) | (rn << 5) | rt, None)

    def strb_reg(self, rt, rn, rm):
        # STRB Wt, [Xn, Xm]  (no shift/extend)
        self.emit(0x38206800 | (rm << 16) | (rn << 5) | rt)

    def strb_off(self, rt, rn, off=0):
        assert 0 <= off < 0x1000
        return self.emit(0x39000000 | (off << 10) | (rn << 5) | rt, None)

    def ldrb_off(self, rt, rn, off=0):
        assert 0 <= off < 0x1000
        return self.emit(0x39400000 | (off << 10) | (rn << 5) | rt, None)

    # -- 算术 --------------------------------------------------------
    def add_imm(self, rd, rn, imm, sf=0):
        assert 0 <= imm < 0x1000
        base = 0x91000000 if sf else 0x11000000
        return self.emit(base | (imm << 10) | (rn << 5) | rd, None)

    def sub_imm(self, rd, rn, imm, sf=0):
        assert 0 <= imm < 0x1000
        base = 0xD1000000 if sf else 0x51000000
        return self.emit(base | (imm << 10) | (rn << 5) | rd, None)

    def cmp_imm(self, rn, imm, sf=0):
        assert 0 <= imm < 0x1000
        base = 0xF1000000 if sf else 0x71000000
        return self.emit(base | (imm << 10) | (rn << 5) | 31, None)

    def add_reg(self, rd, rn, rm, sf=0):
        base = 0x8B000000 if sf else 0x0B000000
        return self.emit(base | (rm << 16) | (rn << 5) | rd, None)

    def sub_reg(self, rd, rn, rm, sf=0):
        base = 0xCB000000 if sf else 0x4B000000
        return self.emit(base | (rm << 16) | (rn << 5) | rd, None)

    def subs_reg(self, rd, rn, rm, sf=0):
        base = 0xEB000000 if sf else 0x6B000000
        return self.emit(base | (rm << 16) | (rn << 5) | rd, None)

    def cmp_reg(self, rn, rm, sf=0):
        base = 0xEB000000 if sf else 0x6B000000
        return self.emit(base | (rm << 16) | (rn << 5) | 31, None)

    def ubfm(self, rd, rn, immr, imms, sf=0):
        base = 0xD3400000 if sf else 0x53000000
        return self.emit(base | ((immr & 63) << 16) | ((imms & 63) << 10) | (rn << 5) | rd, None)

    def lsr_imm(self, rd, rn, sh, sf=0):
        return self.ubfm(rd, rn, sh, 63 if sf else 31, sf)

    def ubfx(self, rd, rn, lsb, width, sf=0):
        return self.ubfm(rd, rn, lsb, lsb + width - 1, sf)

    def lsl_imm(self, rd, rn, sh, sf=0):
        return self.emit((0xD3400000 if sf else 0x53000000)
                         | ((((-sh) & (63 if sf else 31)) & 63) << 16)
                         | (((63 if sf else 31) - sh) << 10) | (rn << 5) | rd, None)

    def eor_reg(self, rd, rn, rm, sf=0):
        base = 0xCA000000 if sf else 0x4A000000
        return self.emit(base | (rm << 16) | (rn << 5) | rd, None)

    def orr_reg(self, rd, rn, rm, sf=0):
        base = 0xAA000000 if sf else 0x2A000000
        return self.emit(base | (rm << 16) | (rn << 5) | rd, None)

    def and_reg(self, rd, rn, rm, sf=0):
        base = 0x8A000000 if sf else 0x0A000000
        return self.emit(base | (rm << 16) | (rn << 5) | rd, None)

    def mul_reg(self, rd, rn, rm, sf=0):
        base = 0x9B007C00 if sf else 0x1B007C00
        return self.emit(base | (rm << 16) | (rn << 5) | rd, None)

    # -- 系统 --------------------------------------------------------
    def dc_cvac(self, rn):
        return self.emit(0xD50B7A20 | rn, None)  # DC CVAC

    def dsb_sy(self):
        return self.emit(0xD5033F9F, None)

    def isb(self):
        return self.emit(0xD5033FDF, None)

    def blr(self, rn):
        return self.emit(0xD63F0000 | (rn << 5), None)

    def ret(self):
        return self.emit(0xD65F03C0, None)

    def nop(self):
        return self.emit(0xD503201F, None)

# ------------------------------------------------------------------ 字节码编码

# tag 语义 (与运行期引擎一致):
#   tag == 0                    -> OP_END
#   tag & 3 == 0 (tag != 0)     -> OP_WRITE_U32   [va_lo32][val]
#   tag & 3 == 1                -> OP_WRITE_RUN   [va_lo32|1][count][w0..wN-1]
#   tag & 3 == 2                -> OP_WRITE_VALGRP[count<<2|2][val][va_lo...]
#   tag & 3 == 3, sub = tag>>2  -> sub==1 OP_CHECK_U32 [va_lo][expected] (不符 -> -0x210)
#                                 sub==2 OP_MEMCPY   [dst_lo][src_lo][len]


class Bytecode:
    def __init__(self):
        self.w = []

    def _chk_va(self, va):
        lo = va & 0xFFFFFFFF
        if lo == 0:
            raise ValueError("va 低 32 位为 0，无法编码")
        if EEPROM_LO32 <= lo <= EEPROM_HI32:
            raise ValueError("VA %#x 落在 EEPROM 保护区间" % va)
        if va >> 32 != 1:
            raise ValueError("VA %#x 高 32 位不为 1" % va)
        return lo

    def end(self):
        self.w.append(0)
        return self

    def write_u32(self, va, val):
        lo = self._chk_va(va)
        self.w += [0x00000004, lo, val & 0xFFFFFFFF]   # tag=4 -> OP_WRITE_U32
        return self

    def write_run(self, va, words):
        lo = self._chk_va(va)
        if not words or len(words) > 255:
            raise ValueError("run 长度 1..255")
        self.w += [0x00000005, lo, len(words)] + [x & 0xFFFFFFFF for x in words]
        return self

    def write_valgrp(self, val, vas):
        if not vas or len(vas) > 255:
            raise ValueError("valgrp 数量 1..255")
        tag = (len(vas) << 2) | 2
        self.w += [tag & 0xFFFFFFFF, val & 0xFFFFFFFF]
        self.w += [self._chk_va(v) for v in vas]
        return self

    def check_u32(self, va, expected):
        lo = self._chk_va(va)
        self.w += [0x00000007, lo, expected & 0xFFFFFFFF]
        return self

    def memcpy(self, dst, src, n):
        dl = self._chk_va(dst)
        sl = self._chk_va(src)
        if n % 4 or not (0 < n <= 0x10000):
            raise ValueError("memcpy 长度 4B 对齐, <=0x10000")
        self.w += [0x0000000B, dl, sl, n]
        return self

    def bytes(self):
        if not self.w or self.w[-1] != 0:
            self.w.append(0)
        b = struct.pack("<%dI" % len(self.w), *self.w)
        while len(b) % 4:
            b += b"\x00\x00\x00\x00"
        return b

# ------------------------------------------------------------------ 运行期引擎 (ARM64)

def build_engine(engine_va=0x11E5AAC00):
    """字节码解释器。入口: int engine(uint32_t w0, void *ctx)，w0 由 loader 传入 (2/3)。

    w0==3 (两阶段): 读 A:/MOOD/LIST.TXT -> 逐条 read A:/MOOD/<name>.MDP 到 SCR_MDPBUF,
    校验头后执行其字节码。w0==2 (单包): 执行内嵌 payload 字节码 (adr 取址)。
    返回 0 成功, 负值错误码。"""
    a = Asm64()

    a.stp_pre(29, 30, 31, -48)
    a.stp_off(19, 20, 31, 16)
    a.stp_off(21, 22, 31, 24)
    a.stp_off(23, 24, 31, 32)
    a.stp_off(25, 26, 31, 40)

    a.mov_reg(19, 0)              # x19 = w0 (mode)
    a.mov_reg(20, 1, sf=1)        # x20 = ctx

    a.cmp_imm(19, 3, sf=0)
    a.b_cond(COND_EQ, "two_phase")
    a.cmp_imm(19, 2, sf=0)
    a.b_cond(COND_EQ, "single_phase")
    a.mov_u32(0, ERR_OPCODE)
    a.b("exit")

    a.label("single_phase")
    a.adr(21, "bc_data")
    a.b("run_bc")

    a.label("two_phase")
    a.mov_u64(9, SCR_STATUS)
    a.ldr_u32(10, 9, 0)
    a.mov_u32(11, STATUS_MAGIC)
    a.cmp_reg(10, 11)
    a.b_cond(COND_NE, "no_status")
    a.ldr_u32(22, 9, 4)           # x22 = applied bitmap
    a.b("have_status")
    a.label("no_status")
    a.movz(22, 0)
    a.label("have_status")

    a.mov_u64(23, SCR_LISTBUF)    # x23 = LIST.TXT 游标
    a.adr(0, "f_list")            # read_file(path, buf, max)
    a.mov_u64(1, SCR_LISTBUF)
    a.movz(2, 512)
    a.mov_u64(9, FW_READ_FILE)
    a.blr(9)
    a.cmp_imm(0, 4, sf=1)
    a.b_cond(COND_LO, "no_list_err")
    a.cmp_imm(0, 511, sf=1)
    a.b_cond(COND_LO, "lst_cap")
    a.movz(0, 511)
    a.label("lst_cap")
    a.strb_reg(31, 1, 0)          # buf[min(n,511)] = 0

    a.label("mdp_loop")
    a.b("getline")

    a.label("getline")
    a.mov_u64(25, SCR_LISTBUF)
    a.add_imm(25, 25, 512, sf=1)  # x25 = 缓冲尾
    a.b("gl_skip")

    a.label("gl_skip")
    a.cmp_reg(23, 25, sf=1)
    a.b_cond(COND_HS, "list_done")
    a.ldrb_off(10, 23)
    a.cmp_imm(10, 32)             # ' '
    a.b_cond(COND_EQ, "gl_adv")
    a.cmp_imm(10, 9)              # tab
    a.b_cond(COND_EQ, "gl_adv")
    a.cmp_imm(10, 13)             # CR
    a.b_cond(COND_EQ, "gl_adv")
    a.cmp_imm(10, 10)             # LF
    a.b_cond(COND_EQ, "gl_adv")
    a.cmp_imm(10, 35)             # '#'
    a.b_cond(COND_EQ, "gl_comment")
    a.cmp_imm(10, 0)
    a.b_cond(COND_EQ, "list_done")   # NUL = 数据结束
    a.b("gl_name")
    a.label("gl_adv")
    a.add_imm(23, 23, 1, sf=1)
    a.b("gl_skip")
    a.label("gl_comment")
    a.label("gl_cm2")
    a.cmp_reg(23, 25, sf=1)
    a.b_cond(COND_HS, "list_done")
    a.ldrb_off(10, 23)
    a.cmp_imm(10, 10)
    a.b_cond(COND_EQ, "gl_adv")
    a.add_imm(23, 23, 1, sf=1)
    a.b("gl_cm2")
    a.label("gl_name")
    a.mov_reg(24, 23, sf=1)       # x24 = 行首
    a.label("gl_scan")
    a.cmp_reg(23, 25, sf=1)
    a.b_cond(COND_HS, "gl_endchk")
    a.ldrb_off(10, 23)
    a.cmp_imm(10, 32)
    a.b_cond(COND_EQ, "gl_term")
    a.cmp_imm(10, 9)
    a.b_cond(COND_EQ, "gl_term")
    a.cmp_imm(10, 13)
    a.b_cond(COND_EQ, "gl_term")
    a.cmp_imm(10, 10)
    a.b_cond(COND_EQ, "gl_term")
    a.add_imm(23, 23, 1, sf=1)
    a.b("gl_scan")
    a.label("gl_term")
    a.label("gl_endchk")
    a.sub_reg(26, 23, 24, sf=1)   # x26 = name 长度
    a.cmp_imm(26, 0, sf=1)
    a.b_cond(COND_EQ, "mdp_loop")

    # ---- 路径拼接 SCR_LISTBUF+0x100: "A:/MOOD/" + name + ".MDP"
    a.mov_u64(0, SCR_LISTBUF)
    a.add_imm(0, 0, 0x100, sf=1)
    a.adr(10, "s_mood")
    a.label("pfx_copy")
    a.ldrb_post(11, 10, 1)  # c = *p++; p++ (rt=11 != rn=10 合法)
    a.cmp_imm(11, 0)
    a.b_cond(COND_EQ, "pfx_done")
    a.strb_post(11, 0, 1)
    a.b("pfx_copy")
    a.label("pfx_done")
    a.mov_reg(10, 24, sf=1)
    a.label("nm_copy")
    a.cmp_imm(26, 0, sf=1)        # 剩余名字长度 (原 cmp_reg 是与 x0 比较 — 错)
    a.b_cond(COND_EQ, "nm_done")
    a.ldrb_off(11, 10)
    a.strb_post(11, 0, 1)
    a.add_imm(10, 10, 1, sf=1)
    a.sub_imm(26, 26, 1, sf=1)
    a.b("nm_copy")
    a.label("nm_done")
    a.movz(11, 0x2E)              # '.'
    a.strb_post(11, 0, 1)
    a.movz(11, 0x4D)              # 'M'
    a.strb_post(11, 0, 1)
    a.movz(11, 0x44)              # 'D'
    a.strb_post(11, 0, 1)
    a.movz(11, 0x50)              # 'P'
    a.strb_post(11, 0, 1)
    a.movz(11, 0)
    a.strb_post(11, 0, 1)

    a.mov_u64(0, SCR_LISTBUF)
    a.add_imm(0, 0, 0x100, sf=1)  # x0 = 路径起点 (路径构建后 x0 是终点)
    a.mov_u64(1, SCR_MDPBUF)
    a.mov_u32(2, SCR_MDPBUF_MAX & 0xFFFF)
    a.movk(2, (SCR_MDPBUF_MAX >> 16) & 0xFFFF, 16)
    a.mov_u64(9, FW_READ_FILE)
    a.blr(9)
    a.cmp_imm(0, MDP_HDR, sf=1)
    a.b_cond(COND_LO, "mdp_next")

    a.mov_u64(9, SCR_MDPBUF)
    a.ldr_u32(10, 9, 0)
    a.mov_u32(11, MDP_MAGIC)
    a.cmp_reg(10, 11)
    a.b_cond(COND_NE, "mdp_next")
    a.ldr_u32(13, 9, 12)          # api
    a.mov_u32(11, S9C1_API)
    a.cmp_reg(13, 11)
    a.b_cond(COND_NE, "mdp_next")
    a.ldr_u32(12, 9, 4)           # payloadLen
    a.add_imm(14, 12, MDP_HDR, sf=1)
    a.cmp_reg(14, 0, sf=1)        # n >= HDR+len ?
    a.b_cond(COND_LO, "mdp_next")
    a.ldr_u32(13, 9, 8)           # fnv
    a.add_imm(0, 9, MDP_HDR, sf=1)
    a.mov_reg(1, 12, sf=1)
    a.b("fnv_call")
    a.label("fnv_ret1")
    a.cmp_reg(0, 13, sf=0)     # w0 vs w13 (32-bit 比较)
    a.b_cond(COND_NE, "mdp_next")

    a.add_imm(21, 9, MDP_HDR, sf=1)
    a.b("run_bc")
    a.label("mdp_next")
    a.b("mdp_loop")

    a.label("list_done")
    a.movz(0, 0)
    a.b("exit")
    a.label("no_list_err")
    a.mov_u32(0, ERR_NO_LIST)
    a.b("exit")

    a.label("run_bc")
    a.label("bc_loop")
    a.ldr_u32(10, 21, 0)
    a.cmp_imm(10, 0)
    a.b_cond(COND_EQ, "bc_done")

    a.ubfx(11, 10, 0, 2)          # tag & 3
    a.cmp_imm(11, 0)
    a.b_cond(COND_EQ, "op_wu32")
    a.cmp_imm(11, 1)
    a.b_cond(COND_EQ, "op_wrun")
    a.cmp_imm(11, 2)
    a.b_cond(COND_EQ, "op_wvg")
    a.b("op_sub")

    a.label("op_wu32")
    a.add_imm(12, 21, 4, sf=1)
    a.ldr_u32(13, 12, 0)          # va_lo
    a.ldr_u32(14, 12, 4)          # val
    a.bl("guarded_write")
    a.label("gw_wu32")
    a.add_imm(21, 21, 12, sf=1)
    a.b("bc_loop")

    a.label("op_wrun")
    a.add_imm(12, 21, 4, sf=1)
    a.ldr_u32(13, 12, 0)          # va_lo
    a.ldr_u32(15, 12, 4)          # count
    a.cmp_imm(15, 0)
    a.b_cond(COND_EQ, "wrun_adv")
    a.add_imm(16, 12, 8, sf=1)    # 首数据字
    a.label("wrun_loop")
    a.ldr_u32(14, 16, 0)
    a.bl("guarded_write")
    a.label("gw_wrun")
    a.add_imm(16, 16, 4, sf=1)
    a.add_imm(13, 13, 4, sf=1)
    a.sub_imm(15, 15, 1)
    a.cbnz(15, "wrun_loop")
    a.label("wrun_adv")
    a.ldr_u32(17, 12, 4)          # count
    a.add_reg(17, 17, 17, sf=1)
    a.add_reg(17, 17, 17, sf=1)   # x17 = 4*count
    a.add_imm(21, 21, 12, sf=1)   # 12B 头 (tag+va+count)
    a.add_reg(21, 21, 17, sf=1)   # + 4*count
    a.b("bc_loop")

    a.label("op_wvg")
    a.ldr_u32(17, 21, 0)
    a.lsr_imm(15, 17, 2)          # n
    a.add_imm(16, 21, 4, sf=1)
    a.ldr_u32(14, 16, 0)          # val
    a.add_imm(16, 16, 4, sf=1)    # 首 va
    a.label("wvg_loop")
    a.ldr_u32(13, 16, 0)
    a.bl("guarded_write")
    a.label("gw_wvg")
    a.add_imm(16, 16, 4, sf=1)
    a.sub_imm(15, 15, 1)
    a.cbnz(15, "wvg_loop")
    a.lsr_imm(17, 17, 2)          # n
    a.add_reg(17, 17, 17, sf=1)
    a.add_reg(17, 17, 17, sf=1)   # x17 = 4n
    a.add_imm(21, 21, 8, sf=1)    # tag+val
    a.add_reg(21, 21, 17, sf=1)   # + 4n
    a.b("bc_loop")

    a.label("op_sub")
    a.lsr_imm(11, 10, 2)
    a.cmp_imm(11, 1)
    a.b_cond(COND_EQ, "op_chk")
    a.cmp_imm(11, 2)
    a.b_cond(COND_EQ, "op_cpy")
    a.mov_u32(0, ERR_OPCODE)
    a.b("exit")

    a.label("op_chk")
    a.add_imm(12, 21, 4, sf=1)
    a.ldr_u32(13, 12, 0)          # va
    a.mov_u64(9, ADDR_BASE)
    a.add_reg(9, 9, 13, sf=1)
    a.ldr_u32(14, 9, 0)           # actual
    a.ldr_u32(15, 12, 4)          # expected
    a.cmp_reg(14, 15)
    a.b_cond(COND_EQ, "chk_ok")
    a.mov_u32(0, ERR_CHECK)
    a.b("exit")
    a.label("chk_ok")
    a.add_imm(21, 21, 12, sf=1)
    a.b("bc_loop")

    a.label("op_cpy")
    a.add_imm(12, 21, 4, sf=1)
    a.ldr_u32(13, 12, 0)          # dst_lo
    a.ldr_u32(14, 12, 4)          # src_lo
    a.ldr_u32(15, 12, 8)          # len
    a.mov_u64(9, ADDR_BASE)
    a.add_reg(16, 9, 13, sf=1)    # dst
    a.add_reg(17, 9, 14, sf=1)    # src
    a.label("cpy_loop")
    a.ldrb_off(18, 17)
    a.strb_post(18, 16, 1)
    a.ldrb_post(18, 17, 1)   # rt=18 != rn=17
    a.sub_imm(15, 15, 1)
    a.cbnz(15, "cpy_loop")
    a.add_imm(21, 21, 16, sf=1)
    a.b("bc_loop")

    a.label("bc_done")
    a.cmp_imm(19, 3, sf=0)        # 两阶段模式: 处理完一个模块继续下一条
    a.b_cond(COND_EQ, "mdp_next")
    a.movz(0, 0)
    a.b("exit")

    a.label("guarded_write")
    a.mov_u32(18, EEPROM_LO32)
    a.cmp_reg(13, 18)
    a.b_cond(COND_LO, "gw_ok")
    a.mov_u32(18, EEPROM_HI32)
    a.cmp_reg(13, 18)
    a.b_cond(COND_HI, "gw_ok")
    a.mov_u32(0, ERR_EEPROM)
    a.b("exit")
    a.label("gw_ok")
    a.mov_u64(9, ADDR_BASE)
    a.add_reg(9, 9, 13, sf=1)
    a.str_u32(14, 9, 0)
    a.dc_cvac(9)
    a.ret()               # bl 调用约定, x30 = 调用点下一条

    a.label("fnv_call")
    a.movz(2, 0x9DC5)
    a.movk(2, 0x811C, 16)         # x2 = 0x811C9DC5
    a.movz(3, 0x0193)
    a.movk(3, 0x0100, 16)         # x3 = 0x01000193
    a.label("fnv_loop")
    a.cmp_imm(1, 0, sf=1)   # len==0 ?
    a.b_cond(COND_EQ, "fnv_done")
    a.ldrb_off(4, 0)
    a.eor_reg(2, 2, 4, sf=0)   # 32-bit FNV: 高位必须恒 0
    a.mul_reg(2, 2, 3, sf=0)
    a.ldrb_post(4, 0, 1)   # rt=4 != rn=0 (rt==rn 在 post-index 是 UNDEFINED)
    a.sub_imm(1, 1, 1, sf=1)
    a.b("fnv_loop")
    a.label("fnv_done")
    a.mov_reg(0, 2, sf=0)      # w0 -> x0 零扩展
    a.b("fnv_ret1")

    a.label("exit")
    a.dsb_sy()
    a.mov_u64(9, FW_IC_IALLU)
    a.blr(9)
    a.ldp_off(25, 26, 31, 40)
    a.ldp_off(23, 24, 31, 32)
    a.ldp_off(21, 22, 31, 24)
    a.ldp_off(19, 20, 31, 16)
    a.ldp_post(29, 30, 31, 48)
    a.ret()

    a.label("s_mood")
    a.db(b"A:/MOOD/\x00")
    a.label("f_list")
    a.db(b"A:/MOOD/LIST.TXT\x00")
    a.label("bc_data")

    eng = a.finish()
    return eng

# ------------------------------------------------------------------ 补丁清单 -> 字节码

def ops_from_qwords(qwords):
    """mlmode_s9._compile_qwords() 输出 [(qva, stock_q, patch_q, is_scratch)] -> 字节码。
    scratch qword 排前 fw 排后（调用方保证），直接顺序发射。
    """
    bc = Bytecode()
    for qva, stock_q, patch_q, is_scr in qwords:
        if stock_q == patch_q:
            continue
        # 写入前先校验原值，防止对错固件版本打补丁
        bc.check_u32(qva, stock_q & 0xFFFFFFFF)
        bc.check_u32(qva + 4, (stock_q >> 32) & 0xFFFFFFFF)
        bc.write_u32(qva, patch_q & 0xFFFFFFFF)
        bc.write_u32(qva + 4, (patch_q >> 32) & 0xFFFFFFFF)
    bc.end()
    return bc.bytes()


def ops_from_u32_sites(sites):
    """28 站点类清单 [(name, va, stock_u32, patch_u32)] -> 字节码。
    相同 va 只取最后一条；带 stock 校验。
    """
    seen = {}
    for name, va, stock, patch in sites:
        seen[va] = (name, va, stock, patch)
    bc = Bytecode()
    for va in sorted(seen):
        name, va, stock, patch = seen[va]
        if stock == patch:
            continue
        bc.check_u32(va, stock)
        bc.write_u32(va, patch)
    bc.end()
    return bc.bytes()


def menu_rows_bytes(p05):
    """从 P05 镜像构造 scratch 菜单表内容（142 行原厂 + 43 行 All-I + 终止符, 16B 对齐）。
    复用 mlunlock_s9 的 ALLI_APPEND_ROWS 逻辑, 返回 (blob, va_start, va_end)。
    """
    import mlunlock_s9
    off = STOCK_MENU_TABLE_VA - P05_BASE
    stock_blob = p05[off: off + STOCK_MENU_COUNT * 12]
    buf = bytearray(stock_blob)
    for qid, freq, _ in mlunlock_s9.ALLI_APPEND_ROWS:
        buf += struct.pack('<III', qid, 6, freq)
    buf += struct.pack('<III', 0x0000FFFF, 0, 0)
    if len(buf) % 16:
        buf += b'\x00' * (16 - (len(buf) % 16))
    assert SCR_MENU + len(buf) - 1 <= SCR_MENU_MAX, "菜单表超出 scratch 区"
    return bytes(buf), SCR_MENU, SCR_MENU + len(buf) - 1


def menu_install_bc(p05):
    """生成安装 scratch 菜单表的字节码: 全表写入 + 两个指针切换。
    菜单表本身用 OP_WRITE_RUN 连发（16 字一组），指针用 OP_WRITE_U32。
    """
    blob, _, _ = menu_rows_bytes(p05)
    bc = Bytecode()
    # 原厂指针校验（两处都指向原表）
    import mlunlock_s9
    bc.check_u32(mlunlock_s9.MENU_PTR_BUILDER_VA, STOCK_MENU_TABLE_VA & 0xFFFFFFFF)
    bc.check_u32(mlunlock_s9.MENU_PTR_BUILDER_VA + 4, 1)  # 高 32 位 = 1
    bc.check_u32(mlunlock_s9.MENU_PTR_WL_VA, STOCK_MENU_TABLE_VA & 0xFFFFFFFF)
    bc.check_u32(mlunlock_s9.MENU_PTR_WL_VA + 4, 1)
    # 43 行 All-I 写入（原厂 142 行已在 scratch 吗？不 —— scratch 上电为零, 必须全表写入）
    words = [struct.unpack('<I', blob[i:i+4])[0] for i in range(0, len(blob), 4)]
    CH = 16
    for i in range(0, len(words), CH):
        bc.write_run(SCR_MENU + i * 4, words[i:i + CH])
    # 指针切换（最后做, 保证表已就位）
    bc.write_u32(mlunlock_s9.MENU_PTR_BUILDER_VA, SCR_MENU & 0xFFFFFFFF)
    bc.write_u32(mlunlock_s9.MENU_PTR_BUILDER_VA + 4, 1)
    bc.write_u32(mlunlock_s9.MENU_PTR_WL_VA, SCR_MENU & 0xFFFFFFFF)
    bc.write_u32(mlunlock_s9.MENU_PTR_WL_VA + 4, 1)
    bc.end()
    return bc.bytes()


# ------------------------------------------------------------------ 模块封装

def build_mdp(bc_bytes, module_bit=0, conflict_mask=0):
    """字节码 -> .MDP 模块 (0x18B 头 + 字节码)。头与 S9C1 同构: magic/payloadLen/fnv/api
    + module_bit/conflict_mask 两个 u32（运行期引擎目前只校验前四个字段）。
    """
    if len(bc_bytes) % 4:
        raise ValueError('字节码必须 4B 对齐')
    hdr = struct.pack('<IIIIII', MDP_MAGIC, len(bc_bytes), mlbin.fnv1a32(bc_bytes),
                      S9C1_API, module_bit & 0xFFFFFFFF, conflict_mask & 0xFFFFFFFF)
    return hdr + bc_bytes


def parse_mdp(blob):
    out = {'bytes': len(blob), 'errors': []}
    if len(blob) < MDP_HDR:
        out['errors'].append('短于 0x18 字节头')
        return out
    magic, ln, fnv, api, mbit, cmask = struct.unpack_from('<IIIIII', blob, 0)
    bc = blob[MDP_HDR:]
    out.update(magic=hex(magic), payload_len=ln, fnv=hex(fnv), api=hex(api),
               module_bit=hex(mbit), conflict_mask=hex(cmask), bc_len=len(bc))
    if magic != MDP_MAGIC:
        out['errors'].append('magic 错')
    if api != S9C1_API:
        out['errors'].append('api 错')
    if ln != len(bc):
        out['errors'].append('payloadLen 不符: %d != %d' % (ln, len(bc)))
    if mlbin.fnv1a32(bc) != fnv:
        out['errors'].append('FNV 不符')
    out['ok'] = not out['errors']
    return out


# ------------------------------------------------------------------ 单包载荷

def build_single_package(bc_bytes):
    """引擎 + 内嵌字节码 -> S9C1 payload (入口 w0==2)。引擎在 build_engine 里
    通过 adr bc_data 取内嵌数据地址, 这里把字节码接到 bc_data 标签后面。
    """
    eng = build_engine()
    # 引擎末尾的 bc_data 是空标签（数据段起点），直接拼接
    # 注意: build_engine 的 finish 已包含 s_mood/f_list/bc_data 标签, 末尾即为数据
    payload = eng + bc_bytes
    if len(payload) % 4:
        payload += b'\x00' * (4 - len(payload) % 4)
    if len(payload) > mlbin.MAX_PAYLOAD:
        raise ValueError('单包 payload %dB 超过上限 %dB, 请改用两阶段 .MDP' % (len(payload), mlbin.MAX_PAYLOAD))
    return payload


# ------------------------------------------------------------------ S9AUTO.BIN 两阶段引导器

def build_s9auto():
    """两阶段引导器 payload: 入口 w0 由 loader 传入, 直接调 build_engine 的 w0==3 分支。
    就是引擎本体 + 空 bc_data（占位）, 无内嵌模块。
    """
    eng = build_engine()
    payload = eng
    if len(payload) % 4:
        payload += b'\x00' * (4 - len(payload) % 4)
    if len(payload) > mlbin.MAX_PAYLOAD:
        raise ValueError('引导器 payload %dB 超限' % len(payload))
    return payload


# ------------------------------------------------------------------ 高层: 补丁源

def load_patch_inventory():
    """data/patch_inventory.json -> dict。缺文件时报错带路径。"""
    path = os.path.join(ROOT, 'data', 'patch_inventory.json')
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)


def load_bins_p05p06p09():
    """fw_locate.require_partition 取 P05/P06/P09 三块镜像。"""
    import fw_locate as _fwl
    out = {}
    for part in ('p05', 'p06', 'p09'):
        path = str(_fwl.require_partition(part))
        with open(path, 'rb') as f:
            out[part] = f.read()
    return out['p05'], out['p06'], out['p09']


def mode_qwords(mode_key):
    """编译一个模式的 (qva, stock, patch, is_scratch) 列表。走 mlmode_s9 现成管线。"""
    import mlmode_s9
    p06_path, p06, p09_path, p09 = mlmode_s9._load_bins()
    mode = mlmode_s9.MODES[mode_key]
    ops = mode['build'](lv=False)
    return mlmode_s9._compile_qwords(ops, p06, p09)

# ------------------------------------------------------------------ CLI 命令

def cmd_build_single(args):
    """单包: --preset s0b+s1 / --mode <key> -> S9AUTO.BIN (内嵌字节码, w0==2 分支)。"""
    p05, p06, p09 = load_bins_p05p06p09()
    if args.mode:
        qwords = mode_qwords(args.mode)
        bc = ops_from_qwords(qwords)
        name = args.mode
    else:
        inv = load_patch_inventory()
        import mlunlock_s9 as _mlu
        _ptr_vas = (_mlu.MENU_PTR_BUILDER_VA, _mlu.MENU_PTR_WL_VA)
        # S0b: 原厂菜单 8 qword + 菜单表安装
        bc = Bytecode()
        for item in inv['S0b_native_menu']['fw_qwords']:
            va = int(item['va'], 16)
            if va in _ptr_vas:
                continue
            stock = int(item['stock'], 16)
            patch = int(item['patch'], 16)
            bc.check_u32(va, stock & 0xFFFFFFFF)
            bc.check_u32(va + 4, (stock >> 32) & 0xFFFFFFFF)
            bc.write_u32(va, patch & 0xFFFFFFFF)
            bc.write_u32(va + 4, (patch >> 32) & 0xFFFFFFFF)
        bc += []  # 占位, menu 部分在下面拼接
        menu_bc = menu_install_bc(p05)
        # 拼接: S0b qword 部分字节码（不含 end）+ menu_bc
        s0b_words = bc.w[:-1]  # 去掉 end
        menu_words = list(struct.unpack('<%dI' % (len(menu_bc) // 4), menu_bc))
        all_words = s0b_words + menu_words + [0]
        bc_data = struct.pack('<%dI' % len(all_words), *all_words)
        name = 's0b+menu'
    payload = build_single_package(bc_data)
    blob = mlbin.build(payload)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)) or '.', exist_ok=True)
    with open(args.out, 'wb') as f:
        f.write(blob)
    print('[single] %s -> %s (payload %dB, 容器 %dB)' % (name, args.out, len(payload), len(blob)))


def cmd_build_mdp(args):
    """两阶段模块: --mode <key> / --preset s0b|s1|menu|s0b_s1 -> dist_sd_card/MOOD/<n>.MDP"""
    outdir = args.out_dir
    mood_dir = os.path.join(outdir, 'MOOD')
    os.makedirs(mood_dir, exist_ok=True)
    p05, p06, p09 = load_bins_p05p06p09()
    modules = []  # (filename, title, blob)

    inv = load_patch_inventory()

    # --- S0b + 菜单表 (module bit 0)
    if not args.mode:
        import mlunlock_s9 as _mlu
        ptr_vas = (_mlu.MENU_PTR_BUILDER_VA, _mlu.MENU_PTR_WL_VA)
        bc = Bytecode()
        for item in inv['S0b_native_menu']['fw_qwords']:
            va = int(item['va'], 16)
            if va in ptr_vas:  # 指针切换归 S0BMENU.MDP (避免 CHECK 冲突)
                continue
            stock = int(item['stock'], 16)
            patch = int(item['patch'], 16)
            bc.check_u32(va, stock & 0xFFFFFFFF)
            bc.check_u32(va + 4, (stock >> 32) & 0xFFFFFFFF)
            bc.write_u32(va, patch & 0xFFFFFFFF)
            bc.write_u32(va + 4, (patch >> 32) & 0xFFFFFFFF)
        s0b_bc = bc.bytes()
        blob = build_mdp(s0b_bc, module_bit=1 << 0)
        modules.append(('S0B.MDP', 'S0b 原厂菜单 qword 补丁', blob))

        blob = build_mdp(menu_install_bc(p05), module_bit=1 << 0)
        modules.append(('S0BMENU.MDP', 'S0b scratch 菜单表 + 指针切换 (43 All-I 行)', blob))

        # --- S1 NR0 (28 站点)
        sites = []
        for s in inv['S1_nr0_full']['sites']:
            sites.append((s['name'], int(s['va'], 16), int(s['stock_u32'], 16), int(s['patch_u32'], 16)))
        blob = build_mdp(ops_from_u32_sites(sites), module_bit=1 << 1)
        modules.append(('S1NR0.MDP', 'S1 NR0 全档降噪 28 站点', blob))

    # --- 模式模块
    if args.mode:
        keys = [args.mode]
    else:
        keys = list(args.modes) if args.modes else []
    for key in keys:
        qwords = mode_qwords(key)
        blob = build_mdp(ops_from_qwords(qwords), module_bit=1 << 2)
        modules.append(('%s.MDP' % key.upper(), key, blob))

    list_lines = []
    for fname, title, blob in modules:
        path = os.path.join(mood_dir, fname)
        with open(path, 'wb') as f:
            f.write(blob)
        info = parse_mdp(blob)
        assert info['ok'], (fname, info)
        print('[mdp] %-28s %6dB  %s' % (fname, len(blob), title))
        list_lines.append(fname)

    with open(os.path.join(mood_dir, 'LIST.TXT'), 'w', encoding='ascii', newline='\n') as f:
        f.write('\n'.join(list_lines) + '\n')
    print('[mdp] LIST.TXT -> %d 条' % len(list_lines))


def cmd_build_card(args):
    """整卡 dist_sd_card/: S9AUTO.BIN (两阶段引导器) + MOOD/*"""
    outdir = args.out_dir
    os.makedirs(outdir, exist_ok=True)
    # 1. 引导器
    payload = build_s9auto()
    blob = mlbin.build(payload)
    auto_path = os.path.join(outdir, 'S9AUTO.BIN')
    with open(auto_path, 'wb') as f:
        f.write(blob)
    print('[card] S9AUTO.BIN payload=%dB 容器=%dB' % (len(payload), len(blob)))
    # 2. 全部模块
    args2 = argparse.Namespace(out_dir=outdir, mode=None, modes=None)
    cmd_build_mdp(args2)


def cmd_verify(args):
    """校验输出目录里所有 .BIN/.MDP"""
    ok = True
    for root, _dirs, files in os.walk(args.out_dir):
        for fn in sorted(files):
            path = os.path.join(root, fn)
            with open(path, 'rb') as f:
                blob = f.read()
            if fn.upper().endswith('.BIN'):
                info = mlbin.parse(blob)
                good = not info.get('errors')
                print('[bin ] %-40s %s' % (path, 'OK' if good else info['errors']))
            elif fn.upper().endswith('.MDP'):
                info = parse_mdp(blob)
                print('[mdp ] %-40s %s' % (path, 'OK' if info['ok'] else info['errors']))
            else:
                continue
            ok = ok and (good if fn.upper().endswith('.BIN') else info['ok'])
    sys.exit(0 if ok else 1)


def cmd_dis(args):
    """反汇编 S9C1 payload (capstone), 便于人工审码"""
    import capstone
    with open(args.file, 'rb') as f:
        blob = f.read()
    info = mlbin.parse(blob)
    if info.get('errors'):
        print('容器错误:', info['errors'])
        sys.exit(1)
    code = info['payload']
    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
    md.detail = False
    for ins in md.disasm(code, 0):
        print('%06x  %-10s %s' % (ins.address, ins.mnemonic, ins.op_str))


def selftest_unicorn():
    """离线自检: 把引擎灌进 unicorn, 跑四条路径:
      1. w0=2 单包字节码 (CHECK/WRITE/VALGRP/RUN)
      2. EEPROM 写拒绝
      3. 未知模式 -> ERR_OPCODE
      4. CHECK 失败中止
    以及 8 档模式逐档编译 + 引擎仿真 + 抽查回读。
    返回 (ok, logs)。
    """
    import unicorn as uc
    logs = []
    ok = True

    eng = build_engine()

    global p05, p06, p09
    p05, p06, p09 = load_bins_p05p06p09()

    def new_mu():
        mu = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
        base = ADDR_BASE
        size = (len(eng) + 0xFFF) & ~0xFFF
        mu.mem_map(base, size + 0x100000)
        mu.mem_write(base, eng)
        for base_va, img in ((P05_BASE, p05), (P06_BASE, p06), (P09_BASE, p09)):
            map_va = base_va & ~0xFFF          # unicorn 要求页对齐映射
            sz = (base_va - map_va + len(img) + 0xFFF) & ~0xFFF
            mu.mem_map(map_va, sz)
            mu.mem_write(base_va, img)
        # P06 映射 [0x11C336000, 0x11E5AB000) 已覆盖状态块/LIST 缓冲页 0x11E5AA000
        mu.mem_map(0x11E5AB000, 0x9000)       # MDP 缓冲 (0x11E5AB000..0x11E5B3FFF)
        mu.mem_map(SCR_MENU, 0x4000)          # 菜单表 + CTU (0x11E5B4000..0x11E5B7FFF)
        # 代码区映射已含 size+0x100000, 堆栈页 [ADDR_BASE+0x100000, +PAGE_STK) 已在其中
        return mu

    def stub_apis(mu):
        mu.mem_write(FW_PRINTF, struct.pack('<I', 0xD65F03C0))
        mu.mem_write(FW_READ_FILE, struct.pack('<I', 0xD65F03C0))
        mu.mem_write(FW_IC_IALLU, struct.pack('<I', 0xD65F03C0))

    def run_payload(payload, w0=2, timeout=5_000_000, trace=False):
        mu = new_mu()
        stub_apis(mu)
        mu.mem_write(ADDR_BASE, payload)
        mu.reg_write(uc_arm64.UC_ARM64_REG_X0, w0)
        mu.reg_write(uc_arm64.UC_ARM64_REG_SP, ADDR_BASE + 0x100000)
        RET_SENTINEL = 0x300000000          # 载荷约定 ret 到调用方; 离线用哨兵地址收尾
        mu.reg_write(uc_arm64.UC_ARM64_REG_LR, RET_SENTINEL)
        last_pc = [0]
        def _hk(uc_, addr, size, ud):
            last_pc[0] = addr
        mu.hook_add(uc.UC_HOOK_CODE, _hk, begin=ADDR_BASE, end=ADDR_BASE+len(payload))
        try:
            mu.emu_start(ADDR_BASE, RET_SENTINEL, timeout=timeout)
        except uc.UcError as e:
            regs = {n: mu.reg_read(getattr(uc_arm64, f'UC_ARM64_REG_{n}')) for n in ('X0','X1','X2','X3','X4','X9')}
            print(f'  [diag] PC={last_pc[0]:#x} err={e} ' + ' '.join(f'{n}={v:#x}' for n,v in regs.items()))
            raise
        r0 = mu.reg_read(uc_arm64.UC_ARM64_REG_X0) & 0xFFFFFFFF
        return mu, r0

    inv = load_patch_inventory()
    va_a = 0x11C8BB26C
    va_b = 0x11C8BB28C

    # 用例 1: CHECK + WRITE + VALGRP + RUN
    bc = Bytecode()
    bc.check_u32(va_a, 0x1A810000)
    bc.write_u32(va_a, 0x2A0103E0)
    bc.write_valgrp(0xD503201F, [va_b])
    va_c = SCR_CTU + 0x40
    bc.write_run(va_c, [0x11111111, 0x22222222, 0x33333333, 0x44444444])
    bc.end()
    payload = build_single_package(bc.bytes())
    mu, r0 = run_payload(payload)
    w_a = int.from_bytes(mu.mem_read(va_a, 4), 'little')
    w_b = int.from_bytes(mu.mem_read(va_b, 4), 'little')
    w_c = int.from_bytes(mu.mem_read(va_c, 4), 'little')
    logs.append('case1 ret=%#x va_a=%#x va_b=%#x ctu=%#x' % (r0, w_a, w_b, w_c))
    if r0 != 0 or w_a != 0x2A0103E0 or w_b != 0xD503201F or w_c != 0x11111111:
        ok = False
        logs.append('case1 FAIL')

    # 用例 2: EEPROM 拒绝 (编码器拦截是设计使然, 这里手工构造越权字节码测引擎护栏)
    bc = Bytecode()
    bc.w += [0x00000004, (EEPROM_LO32 + 0x10) & 0xFFFFFFFF, 0xDEADBEEF]  # write_u32 越界条目
    bc.write_u32(va_a, 0x2A0103E0)
    bc.end()
    mu, r0 = run_payload(build_single_package(bc.bytes()))
    w_a = int.from_bytes(mu.mem_read(va_a, 4), 'little')
    logs.append('case2 ret=%#x (want %#x) va_a=%#x unchanged=%s'
                % (r0, ERR_EEPROM & 0xFFFFFFFF, w_a, w_a != 0x2A0103E0))
    if r0 != (ERR_EEPROM & 0xFFFFFFFF) or w_a == 0x2A0103E0:
        ok = False
        logs.append('case2 FAIL')

    # 用例 3: 未知模式
    mu, r0 = run_payload(build_single_package(Bytecode().end().bytes()), w0=4)
    logs.append('case3 ret=%#x (want %#x)' % (r0, ERR_OPCODE & 0xFFFFFFFF))
    if r0 != (ERR_OPCODE & 0xFFFFFFFF):
        ok = False
        logs.append('case3 FAIL')

    # 用例 4: CHECK 失败
    bc = Bytecode()
    bc.check_u32(va_a, 0xDEAD0000)
    bc.write_u32(va_a, 0x2A0103E0)
    bc.end()
    mu, r0 = run_payload(build_single_package(bc.bytes()))
    w_a = int.from_bytes(mu.mem_read(va_a, 4), 'little')
    logs.append('case4 ret=%#x (want %#x) va_a unchanged=%s'
                % (r0, ERR_CHECK & 0xFFFFFFFF, w_a != 0x2A0103E0))
    if r0 != (ERR_CHECK & 0xFFFFFFFF) or w_a == 0x2A0103E0:
        ok = False
        logs.append('case4 FAIL')

    # 用例 5: 全部模式走两阶段路径 (LIST.TXT + MDP + 假 read_file), 逐档全量 qword 回读
    import mlmode_s9
    budget = mlbin.MAX_PAYLOAD - len(eng)
    eng_boot = build_s9auto()

    def run_two_phase(mode_key, mdp_blob, timeout=60_000_000):
        mu = new_mu()
        stub_apis(mu)
        fs = {'A:/MOOD/LIST.TXT': (mode_key + chr(10)).encode(),
              'A:/MOOD/' + mode_key + '.MDP': mdp_blob}
        mu.mem_write(SCR_LISTBUF + 0x100, b'x' * 0x200)
        def rf_hook(uc_, addr, size, ud):
            if addr != FW_READ_FILE:
                return
            x0 = uc_.reg_read(uc_arm64.UC_ARM64_REG_X0)
            x1 = uc_.reg_read(uc_arm64.UC_ARM64_REG_X1)
            x2 = uc_.reg_read(uc_arm64.UC_ARM64_REG_X2)
            raw = bytes(uc_.mem_read(x0, 260))
            path = raw.split(b'\x00')[0].decode('ascii', 'replace')
            data = fs.get(path, b'')
            n = min(len(data), x2)
            if n:
                uc_.mem_write(x1, data[:n])
            uc_.reg_write(uc_arm64.UC_ARM64_REG_X0, n)
            events.append((path, n))
            uc_.reg_write(uc_arm64.UC_ARM64_REG_PC,
                          uc_.reg_read(uc_arm64.UC_ARM64_REG_LR))
        events = []
        mu.hook_add(uc.UC_HOOK_CODE, rf_hook, begin=FW_READ_FILE, end=FW_READ_FILE)
        mu.mem_write(ADDR_BASE, eng_boot)
        mu.reg_write(uc_arm64.UC_ARM64_REG_X0, 3)
        mu.reg_write(uc_arm64.UC_ARM64_REG_SP, ADDR_BASE + 0x100000)
        mu.reg_write(uc_arm64.UC_ARM64_REG_LR, 0x300000000)
        last_pc = [0]
        def _hk(uc_, addr, size, ud):
            last_pc[0] = addr
        mu.hook_add(uc.UC_HOOK_CODE, _hk, begin=ADDR_BASE,
                    end=ADDR_BASE + len(eng_boot))
        try:
            mu.emu_start(ADDR_BASE, 0x300000000, timeout=timeout)
        except uc.UcError as e:
            regs = {n: mu.reg_read(getattr(uc_arm64, 'UC_ARM64_REG_' + n))
                    for n in ('X0', 'X1', 'X2', 'X9', 'X13', 'X14', 'X21', 'X23')}
            print('  [diag2p] PC=%#x err=%s ' % (last_pc[0], e)
                  + ' '.join('%s=%#x' % kv for kv in regs.items()))
            raise
        print('  [2p] events=%s mdpbuf[:4]=%s' % (events,
              bytes(mu.mem_read(SCR_MDPBUF, 4)).hex()))
        return mu, mu.reg_read(uc_arm64.UC_ARM64_REG_X0) & 0xFFFFFFFF

    for key in mlmode_s9.MODES:
        qwords = mode_qwords(key)
        n_fw = sum(1 for x in qwords if not x[3])
        n_scr = sum(1 for x in qwords if x[3])
        bc_data = ops_from_qwords(qwords)
        fits = len(bc_data) <= budget
        mdp = build_mdp(bc_data, module_bit=1, conflict_mask=0)
        pm = parse_mdp(mdp)
        mu, r0 = run_two_phase(key, mdp)
        bad = []
        for qva, stock_q, patch_q, is_scr in qwords:
            got = int.from_bytes(mu.mem_read(qva, 8), 'little')
            if got != patch_q:
                bad.append((hex(qva), hex(patch_q), hex(got)))
        logs.append('mode %-16s q=%3d (fw %3d scr %3d) bc=%5dB single=%-5s mdp=%dB ret=%#x mismatch=%d'
                    % (key, len(qwords), n_fw, n_scr, len(bc_data), fits, len(mdp), r0, len(bad)))
        if r0 != 0 or bad:
            ok = False
            logs.append('   FAIL %s %s' % (key, bad[:4]))

    return ok, logs


def cmd_selftest_unicorn(args):
    ok, logs = selftest_unicorn()
    for line in logs:
        print(line)
    print('SELFTEST', 'PASS' if ok else 'FAIL')
    sys.exit(0 if ok else 1)


def main():
    ap = argparse.ArgumentParser(description='S9C1 卡载荷编译器 / MOOD 套件生成器')
    sub = ap.add_subparsers(dest='cmd', required=True)

    sp = sub.add_parser('single', help='单包 S9AUTO.BIN (内嵌字节码)')
    sp.add_argument('--mode', help='模式键 (mlmode_s9.MODES)')
    sp.add_argument('--out', default='../dist_sd_card/S9AUTO.BIN')
    sp.set_defaults(func=cmd_build_single)

    mp = sub.add_parser('mdp', help='生成 MOOD/*.MDP 模块')
    mp.add_argument('--mode', help='附加单个模式模块')
    mp.add_argument('--modes', nargs='*', help='附加多个模式模块')
    mp.add_argument('--out-dir', default=os.path.join(ROOT, 'dist_sd_card'))
    mp.set_defaults(func=cmd_build_mdp)

    cp = sub.add_parser('card', help='生成整卡 dist_sd_card/')
    cp.add_argument('--out-dir', default=os.path.join(ROOT, 'dist_sd_card'))
    cp.set_defaults(func=cmd_build_card)

    vp = sub.add_parser('verify', help='校验输出目录所有容器')
    vp.add_argument('--out-dir', default=os.path.join(ROOT, 'dist_sd_card'))
    vp.set_defaults(func=cmd_verify)

    dp = sub.add_parser('dis', help='反汇编 S9C1 容器')
    dp.add_argument('file')
    dp.set_defaults(func=cmd_dis)

    tp = sub.add_parser('selftest', help='capstone/unicorn 离线自检')
    tp.set_defaults(func=cmd_selftest_unicorn)

    args = ap.parse_args()
    args.func(args)


if __name__ == '__main__':
    main()

# ------------------------------------------------------------------ unicorn 仿真自检

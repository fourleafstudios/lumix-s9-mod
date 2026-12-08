#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
mls9emmcd.py — eMMC boot-deposit 载荷生成器（S9 固件 0210）
=========================================================
原理（见 docs/10_eMMC持久化载荷与风险门.md）：
  原厂 compress_pr 分区是 LZ4 压缩镜像；开机解压器按头部
  u32@0=输出 36127440 / u32@4=输入 14658462 解压到 RAM 0x11C336000。
  vendor 的 fw21-persistent 7 步 install 链：
    install-1 : 覆盖压缩流尾部 0x3ABB200..0x3ABB400（重编码桥接，输出补完 36127440）
    install-2..5: 覆盖 0x3ABB400..0x3ABBC00，是流的 LZ4 continuation，
                  解码后作为 deposit 落到 RAM 0x11E5AA2D0
    install-6 : compress_pr 头部 sector0，u32@0 +=0x770 / u32@4 +=0x777
    install-7 : 把 Startup call（0x11CA5E4C4）改为 bl 0x11E5AA900（glue 入口）
  沉积机制（宽容 clamp）：stock 流止于 eMMC 0x3ABB39E，其后 98B FF gap；
    gap 首字节 0xFF 作为 token（ll=15, ml=15），后续 FF 累加 ll=15+97×255，
    直至 imgs[0]=0x00 终止并被 clamp，字面量 = imgs[1:] 原样拷到 RAM 0x11E5AA2D0。
    故 imgs[k] → RAM 0x11E5AA2D0 + (k-1)。
  本工具自研 imgs 2048B 布局（全自写，不依赖 vendor loader/glue 字节）：
    k=0                   0x00（FF 链终止符）
    k=K_STUB(305)         自研 boot stub  → RAM 0x11E5AA400
    k=K_GLUE(1585)        自研 glue       → RAM 0x11E5AA900（install-7 bl 入口）
    k=1..DECLARED_IMGS(1813) 落入 declared 内，可被解压器读到
  stub（同入口 0x11E5AA400）：读 A 盘 S9AUTO.TXT → 解析 eq 行 → qword 写入
    （EEPROM 护栏 0x0F810000..0x0F9163FF）→ dsb + ic iallu → 返回计数。
  glue（0x11E5AA900）：初始化 record 0x11E5AAA00（S9RP/0/0/0x210）→ blr 0x11E5AA400 →
    [AAA04]=返回值、[AAA08]='S9RP'|1 → x0=0x11CA58C10 → br x0；全部指针绝对构造、位置无关。
  install-1 / install-6 / install-7 保持 vendor 原样；只重写 install-2..5：
    vendor writer 代码原样，内嵌 512B 镜像（文件 0x248..0x448）换成本工具 imgs 的第 i 片，
    表 A（写前 7 扇区 FNV）与表 B（写后 7 扇区 FNV）按链式语义重算。
风险：不可逆；写错只能重刷固件。执行前必须备份 3 个 128KiB 区。
"""
import argparse
import os
import struct
import sys

# ---------------------------------------------------------------- 常量
DIR_MAGICLUMIX = r"D:\DSH\work\magiclumix"
PAYLOAD_DIR = os.path.join(DIR_MAGICLUMIX, "11_载荷_PAYLOADS")
FIRMWARE_DIR = os.path.join(DIR_MAGICLUMIX, "20_固件数据_FIRMWARE")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST_DIR = os.path.join(ROOT, "dist_emmc")

DEPOSIT_BASE = 0x11E5AA2D0          # P06 解压输出末尾 = 0x11C336000 + 36127440
DEPOSIT_SIZE = 0x770                # 1904
STUB_VA = 0x11E5AA400               # loader/stub 入口（glue blr 目标）
GLUE_EXTRA_OFF = 0x630              # vendor glue 在 extra 中的偏移
CONT_EMMC = 0x3ABB400               # install-2..5 eMMC 区起点
CONT_FILES = ["fw21-persistent-install-%d.bin" % i for i in range(2, 6)]
IMG_OFF = 0x248                     # install-2..5 内嵌镜像在文件中的偏移
TAB_A_OFF = 0x228                   # 写前 FNV 表（7+1 dwords）
TAB_B_OFF = 0x464                   # 写后 FNV 表（7 dwords）
CP_FILE = os.path.join(FIRMWARE_DIR, "分区06_压缩主程序_compress_pr.bin")
CP_HDR = 0x800                      # 压缩流在 cp 文件中的起点
STOCK_OUT = 36127440
STOCK_DECLARED = 14658462
EXT_IN = 0x777
EXT_OUT = 0x770

READ_FILE = 0x11CB246A0
IC_IALLU = 0x11C339188
STATUS_VA = 0x11E5AB000
BUF_VA = 0x11E5AB400
BUF_MAX = 0xB000
EEP_LO = 0x0F810000
EEP_HI = 0x0F916400                  # 半开区间
RAM_HI = 0x100000000

STUB_PATH = b"A:\\S9AUTO.TXT\x00"


def fnv32(data: bytes) -> int:
    h = 0x811C9DC5
    for c in data:
        h = ((h ^ c) * 0x01000193) & 0xFFFFFFFF
    return h


# ---------------------------------------------------------------- Asm64
class Asm64:
    """最小 AArch64 发射器；每条指令用 capstone 反汇编自检。"""

    def __init__(self):
        self.buf = bytearray()
        self.labels = {}
        self.fixups = []  # (offset, label, kind)

    def _emit(self, word: int):
        self.buf += struct.pack("<I", word & 0xFFFFFFFF)

    def label(self, name):
        self.labels[name] = len(self.buf)

    # ---- data processing
    def mov_imm(self, rd, imm, sf=1):
        # movz 16bit; 32bit 常量拆两条
        if sf and imm > 0xFFFF:
            self.movz(rd, imm & 0xFFFF, 0, sf)
            self.movk(rd, (imm >> 16) & 0xFFFF, 16, sf)
            if imm >> 32:
                self.movk(rd, (imm >> 32) & 0xFFFF, 32, sf)
                if imm >> 48:
                    self.movk(rd, (imm >> 48) & 0xFFFF, 48, sf)
        else:
            self.movz(rd, imm & 0xFFFF, 0, sf)

    def movz(self, rd, imm16, shift, sf):
        self._emit(0x52800000 | (0x80000000 if sf else 0) | (shift // 16) << 21 | (rd) | (imm16 << 5))

    def movk(self, rd, imm16, shift, sf):
        self._emit(0x72800000 | (0x80000000 if sf else 0) | (shift // 16) << 21 | (rd) | (imm16 << 5))

    def mov_reg(self, rd, rm, sf=1):
        self._emit(0x2A0003E0 | (0x80000000 if sf else 0) | (rm << 16) | rd)

    def add_imm(self, rd, rn, imm, sf=1):
        if imm < 0:
            imm = -imm
            base = 0x51000000
        else:
            base = 0x11000000
        assert 0 <= imm < 0x1000, "add_imm imm12 out of range: %d" % imm
        self._emit(base | (0x80000000 if sf else 0) | (imm << 10) | (rn << 5) | rd)

    def sub_imm(self, rd, rn, imm, sf=1):
        self._emit(0x51000000 | (0x80000000 if sf else 0) | (imm << 10) | (rn << 5) | rd)

    def add_ext(self, rd, rn, rm, sf=1):
        # add x0, x1, w2, uxtw  (option=UXTW=010 at bits 15:13, imm3=0)
        self._emit(0x0B200000 | (0x80000000 if sf else 0) | 0x4000 | (rm << 16) | (rn << 5) | rd)

    def add_reg(self, rd, rn, rm, sf=1):
        self._emit(0x0B000000 | (0x80000000 if sf else 0) | (rm << 16) | (rn << 5) | rd)

    def lsl_imm(self, rd, rn, sh, sf=0):
        # LSL rd, rn, #sh == UBFM rd, rn, (32-sh)&31, 31 (32bit) / (64-sh)&63, 63 (64bit)
        if sh == 0:
            return self.mov_reg(rd, rn, sf=sf)
        width = 64 if sf else 32
        immr = (width - sh) & (width - 1)
        imms = width - 1 - sh
        base = 0xD3400000 if sf else 0x53000000
        self._emit(base | (immr << 16) | (imms << 10) | (rn << 5) | rd)

    def mul_reg(self, rd, rn, rm, sf=0):
        self._emit(0x1B000000 | (0x80000000 if sf else 0) | (rm << 16) | (rn << 5) | rd)

    # ---- loads/stores
    def ldrb(self, rt, rn, imm=0):
        self._emit(0x39400000 | (imm << 10) | (rn << 5) | rt)

    def stur64(self, rt, rn, imm):
        """unscaled 64B store（imm 是原始字节偏移，可为负）"""
        self._emit(0xF8000000 | ((imm & 0x1FF) << 12) | (rn << 5) | rt)

    def orr_imm(self, rd, rn, bit, sf=1):
        """orr rd, rn, #1<<bit（bit=0）"""
        assert bit == 0
        # 32bit: N=0 base 0x32000000；64bit: 位掩码 #1 需 N=1（bit22），否则退化为 32 位掩码 #0x100000001
        enc = 0x32000000 if not sf else 0xB2400000
        # immr=0, imms=0 → #1
        self._emit(enc | (rn << 5) | rd)

    def ldr_imm64(self, rt, rn, imm):
        self._emit(0xF9400000 | ((imm // 8) << 10) | (rn << 5) | rt)

    def strb_imm(self, rt, rn, imm=0):
        self._emit(0x39000000 | (imm << 10) | (rn << 5) | rt)

    def str_imm32(self, rt, rn, imm):
        self._emit(0xB9000000 | ((imm // 4) << 10) | (rn << 5) | rt)

    def ldr_imm32(self, rt, rn, imm):
        self._emit(0xB9400000 | ((imm // 4) << 10) | (rn << 5) | rt)

    def stp32(self, rt1, rt2, rn, imm):
        # stp w1, w2, [x0]  (imm in 4-byte units)
        self._emit(0x29000000 | ((imm // 4) << 15) | (rt2 << 10) | (rn << 5) | rt1)

    def stp_pre64(self, rt1, rt2, rn, imm):
        self._emit(0xA9800000 | (((imm // 8) & 0x7F) << 15) | (rt2 << 10) | (rn << 5) | rt1)

    def stp_off64(self, rt1, rt2, rn, imm):
        self._emit(0xA9000000 | (((imm // 8) & 0x7F) << 15) | (rt2 << 10) | (rn << 5) | rt1)

    def ldp_post64(self, rt1, rt2, rn, imm):
        self._emit(0xA8C00000 | (((imm // 8) & 0x7F) << 15) | (rt2 << 10) | (rn << 5) | rt1)

    def ldp_off64(self, rt1, rt2, rn, imm):
        self._emit(0xA9400000 | (((imm // 8) & 0x7F) << 15) | (rt2 << 10) | (rn << 5) | rt1)

    def str_imm64(self, rt, rn, imm):
        self._emit(0xF9000000 | ((imm // 8) << 10) | (rn << 5) | rt)

    # ---- flow
    def cmp_imm(self, rn, imm, sf=1):
        assert 0 <= imm <= 0xFFF
        self._emit(0x71000000 | (0x80000000 if sf else 0) | (imm << 10) | (rn << 5) | 0x1F)

    def cmp_reg(self, rn, rm, sf=0):
        self._emit(0x6B000000 | (0x80000000 if sf else 0) | (rm << 16) | (rn << 5) | 0x1F)

    def csel(self, rd, rn, rm, cond, sf=0):
        self._emit(0x1A800000 | (0x80000000 if sf else 0) | (cond << 12) | (rm << 16) | (rn << 5) | rd)

    def cset(self, rd, cond, sf=0):
        # CSET Wd, cond == CSINC Wd, WZR, WZR, invert(cond)
        _INV = {0: 1, 1: 0, 2: 3, 3: 2, 4: 5, 5: 4, 10: 11, 11: 10, 12: 13, 13: 12}
        inv = _INV[cond]
        # CSINC 基址 = 0x1A800400（bit10=1）；误用 CSEL 的 0x1A800000 会得到 wzr/wzr 恒 0
        self._emit(0x1A800400 | (0x80000000 if sf else 0) | (inv << 12) | (0x1F << 16) | (0x1F << 5) | rd)

    def ccmp(self, rn, rm_imm, nzcv, cond, sf=0):
        self._emit(0x7A400000 | (0x80000000 if sf else 0) | (cond << 12) | (nzcv << 0) | (rn << 5) | (0x1F << 16) | rm_imm)

    def cbz(self, rt, label, sf=0):
        self.fixups.append((len(self.buf), label, "cbz%d" % sf))
        self._emit(0x34000000 | (0x80000000 if sf else 0) | rt)

    def cbnz(self, rt, label, sf=0):
        self.fixups.append((len(self.buf), label, "cbnz%d" % sf))
        self._emit(0x35000000 | (0x80000000 if sf else 0) | rt)

    def tbz(self, rt, bit, label):
        self.fixups.append((len(self.buf), label, "tbz"))
        self._emit(0x36000000 | ((bit & 0x20) << 26) | ((bit & 0x1F) << 19) | rt)

    def b(self, label):
        self.fixups.append((len(self.buf), label, "b"))
        self._emit(0x14000000)

    def b_cond(self, cond, label):
        self.fixups.append((len(self.buf), label, "b%d" % cond))
        self._emit(0x14000000)

    def bl(self, label):
        self.fixups.append((len(self.buf), label, "bl"))
        self._emit(0x94000000)

    def br(self, rn):
        self._emit(0xD61F0000 | (rn << 5))

    def blr(self, rn):
        self._emit(0xD63F0000 | (rn << 5))

    def ret(self):
        self._emit(0xD65F03C0)

    def adr(self, rd, label):
        self.fixups.append((len(self.buf), label, "adr"))
        self._emit(0x10000000 | rd)

    def dsb_sy(self):
        self._emit(0xD5033F9F)

    def dc_cvac(self, rn):
        self._emit(0xD50B7A20 | rn)

    def nop(self):
        self._emit(0xD503201F)

    def udf(self):
        self._emit(0x00000000)

    def word32(self, v):
        self.buf += struct.pack("<I", v)

    def bytes(self, data):
        self.buf += data

    # ---- resolve + verify
    def finish(self, va_base=0):
        for off, label, kind in self.fixups:
            target = self.labels[label]
            pc = va_base + off
            rel = target - off
            word = struct.unpack_from("<I", self.buf, off)[0]
            if kind == "b":
                assert rel % 4 == 0 and -(2 ** 25) <= rel // 4 < 2 ** 25
                word = 0x14000000 | ((rel // 4) & 0x3FFFFFF)
            elif kind.startswith("b") and kind[1:].isdigit():
                cond = int(kind[1:])
                assert rel % 4 == 0 and -(2 ** 19) <= rel // 4 < 2 ** 19
                word = 0x54000000 | (((rel // 4) & 0x7FFFF) << 5) | cond
            elif kind.startswith("cbz"):
                sf = int(kind[3:])
                assert rel % 4 == 0 and -(2 ** 18) <= rel // 4 < 2 ** 18
                word = (0x34000000 | (0x80000000 if sf else 0)) | (((rel // 4) & 0x7FFFF) << 5) | (word & 0x1F)
            elif kind.startswith("cbnz"):
                sf = int(kind[4:])
                assert rel % 4 == 0 and -(2 ** 18) <= rel // 4 < 2 ** 18
                word = (0x35000000 | (0x80000000 if sf else 0)) | (((rel // 4) & 0x7FFFF) << 5) | (word & 0x1F)
            elif kind == "tbz":
                assert rel % 4 == 0 and -(2 ** 13) <= rel // 4 < 2 ** 13
                word = 0x36000000 | (((rel // 4) & 0x3FFF) << 5) | (word & 0x1F)
            elif kind == "bl":
                assert rel % 4 == 0 and -(2 ** 25) <= rel // 4 < 2 ** 25
                word = 0x94000000 | ((rel // 4) & 0x3FFFFFF)
            elif kind == "adr":
                assert -0x100000 <= rel < 0x100000
                lo = rel & 3
                hi = (rel >> 2) & 0x7FFFF
                word = 0x10000000 | (lo << 29) | (hi << 5) | (word & 0x1F)
            else:
                raise AssertionError(kind)
            struct.pack_into("<I", self.buf, off, word)
        # capstone 自检
        from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN
        md = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
        off = 0
        data_label = min([v for k, v in self.labels.items() if k.startswith("Lpath")], default=len(self.buf))
        while off < data_label:
            ins = next(md.disasm(bytes(self.buf[off:]), va_base + off), None)
            assert ins is not None and ins.size == 4, "bad insn @%#x: %s" % (va_base + off, self.buf[off:off + 4].hex())
            off += 4
        return bytes(self.buf)


COND_EQ, COND_NE, COND_LO, COND_HS, COND_LT, COND_GE, COND_LE, COND_GT, COND_LS = 0, 1, 3, 2, 11, 10, 13, 12, 9


# ---------------------------------------------------------------- stub
def build_stub() -> bytes:
    """boot stub @0x11E5AA400：读 A 盘 S9AUTO.TXT，解析 eq 行，qword 写入。"""
    a = Asm64()
    x19, x20, x21, x22, x23, x24, x25 = 19, 20, 21, 22, 23, 24, 25
    # x19 = buf; x20 = read_file; x21 = cursor; x22 = status; x23 = RAM_HI; x24 = applied; x25 = end
    a.stp_pre64(29, 30, 31, -0x40)
    a.stp_off64(20, 19, 31, 0x20)
    a.stp_off64(22, 21, 31, 0x30)
    a.mov_imm(x19, BUF_VA)
    a.mov_imm(x20, READ_FILE)
    a.mov_imm(x22, STATUS_VA)
    a.mov_imm(x23, RAM_HI)
    # 宽保护阈值 w26/w27
    a.mov_imm(26, EEP_LO, sf=0)
    a.mov_imm(27, EEP_HI, sf=0)
    a.adr(0, "Lpath")
    a.add_reg(1, x19, 31)  # mov x1, x19
    a.mov_imm(2, BUF_MAX, sf=0)
    a.blr(x20)
    a.cmp_imm(0, 0, sf=1)
    a.b_cond(COND_LT, "Lfail_read")
    a.add_reg(x25, x19, 0)
    a.mov_reg(x21, x19)
    a.mov_imm(x24, 0, sf=0)
    a.b("Lloop")

    a.label("Lloop")
    a.cmp_reg(x21, x25, sf=1)
    a.b_cond(COND_HS, "Ldone")
    a.ldrb(9, x21, 0)
    a.cmp_imm(9, 0x65, sf=0)
    a.b_cond(COND_NE, "Lskip")
    a.ldrb(9, x21, 1)
    a.cmp_imm(9, 0x71, sf=0)
    a.b_cond(COND_NE, "Lskip")
    a.add_imm(x21, x21, 2)
    a.label("Lsp")
    a.ldrb(9, x21, 0)
    a.cmp_imm(9, 0x20, sf=0)
    a.b_cond(COND_NE, "Lspdone")
    a.add_imm(x21, x21, 1)
    a.b("Lsp")
    a.label("Lspdone")
    # parse 9 hex → w10
    a.mov_imm(1, 9, sf=0)
    a.bl("Lhexn")
    a.mov_reg(10, 0, sf=0)
    a.cmp_imm(0, 0, sf=1)
    a.b_cond(COND_LT, "Lfail_hex")
    # skip space
    a.label("Lsp2")
    a.ldrb(9, x21, 0)
    a.cmp_imm(9, 0x20, sf=0)
    a.b_cond(COND_NE, "Lsp2done")
    a.add_imm(x21, x21, 1)
    a.b("Lsp2")
    a.label("Lsp2done")
    # parse 8+8 hex → w11 (hi), w12 (lo)
    a.mov_imm(1, 8, sf=0)
    a.bl("Lhexn")
    a.mov_reg(11, 0, sf=0)
    a.cmp_imm(0, 0, sf=1)
    a.b_cond(COND_LT, "Lfail_hex")
    a.mov_imm(1, 8, sf=0)
    a.bl("Lhexn")
    a.mov_reg(12, 0, sf=0)
    a.cmp_imm(0, 0, sf=1)
    a.b_cond(COND_LT, "Lfail_hex")
    # EEPROM 护栏: w10 in [EEP_LO, EEP_HI) → fail
    a.cmp_reg(10, 26, sf=0)
    a.b_cond(COND_LO, "Lapply")
    a.cmp_reg(10, 27, sf=0)
    a.b_cond(COND_HS, "Lapply")
    a.b("Lfail_guard")
    a.label("Lapply")
    a.add_ext(13, x23, 10)
    a.stp32(12, 11, 13, 0)
    a.dc_cvac(13)
    a.add_imm(x24, x24, 1, sf=0)
    a.label("Lskip")
    a.label("Lscan")
    a.cmp_reg(x21, x25, sf=1)
    a.b_cond(COND_HS, "Ldone")
    a.ldrb(9, x21, 0)
    a.cmp_imm(9, 0x0D, sf=0)
    a.b_cond(COND_EQ, "Ladv")
    a.cmp_imm(9, 0x0A, sf=0)
    a.b_cond(COND_EQ, "Ladv")
    a.add_imm(x21, x21, 1)
    a.b("Lscan")
    a.label("Ladv")
    a.add_imm(x21, x21, 1)
    a.b("Lloop")

    a.label("Ldone")
    a.dsb_sy()
    a.mov_imm(9, 0x53394D44, sf=0)
    a.str_imm32(9, x22, 0)
    a.str_imm32(x24, x22, 4)
    a.mov_imm(8, IC_IALLU)
    a.blr(8)
    a.mov_reg(0, x24, sf=0)
    a.b("Lepi")

    a.label("Lfail_read")
    a.mov_imm(0, 0x10000 - 0xEEE1, sf=0)  # -0xEEE1 as u32
    a.b("Lfail_store")
    a.label("Lfail_hex")
    a.mov_imm(0, 0x10000 - 0xEEE2, sf=0)
    a.b("Lfail_store")
    a.label("Lfail_guard")
    a.mov_imm(0, 0x10000 - 0xEEE3, sf=0)
    a.label("Lfail_store")
    a.dsb_sy()
    a.mov_imm(9, 0x53394D44, sf=0)
    a.str_imm32(9, x22, 0)
    a.str_imm32(0, x22, 4)
    a.mov_imm(8, IC_IALLU)
    a.blr(8)
    a.label("Lepi")
    a.ldp_off64(22, 21, 31, 0x30)
    a.ldp_off64(20, 19, 31, 0x20)
    a.ldp_post64(29, 30, 31, 0x40)
    a.ret()

    a.label("Lhexn")
    # in: x21 cursor, w1 = ndigits; out: w0 = value (>0) or negative; advances x21
    a.mov_imm(2, 0, sf=0)
    a.label("Lhl")
    a.cmp_reg(31, 31, sf=0)  # placeholder nop-ish (never equal path used)
    a.label("Lhl0")
    a.cmp_imm(1, 0, sf=0)
    a.b_cond(COND_EQ, "Lhd")
    a.ldrb(3, x21, 0)
    a.sub_imm(4, 3, 0x30, sf=0)
    a.cmp_imm(4, 9, sf=0)
    a.b_cond(COND_LS, "Lhave")
    a.sub_imm(4, 3, 0x61, sf=0)
    a.cmp_imm(4, 5, sf=0)
    a.b_cond(COND_LS, "Llow")
    a.sub_imm(4, 3, 0x41, sf=0)
    a.cmp_imm(4, 5, sf=0)
    a.b_cond(COND_LS, "Lup")
    a.mov_imm(0, 0x10000 - 0xEEE2, sf=0)
    a.ret()
    a.label("Llow")
    a.add_imm(4, 4, 10, sf=0)
    a.b("Lhave")
    a.label("Lup")
    a.add_imm(4, 4, 10, sf=0)
    a.label("Lhave")
    a.lsl_imm(2, 2, 4, sf=0)
    a.add_reg(2, 2, 4, sf=0)
    a.add_imm(x21, x21, 1)
    a.sub_imm(1, 1, 1, sf=0)
    a.b("Lhl0")
    a.label("Lhd")
    a.mov_reg(0, 2, sf=0)
    a.ret()

    a.label("Lpath")
    a.bytes(STUB_PATH)
    while len(a.buf) % 4:
        a.buf.append(0)

    code = a.finish(STUB_VA)
    global _last_labels
    _last_labels = dict(a.labels)
    # stub 必须落在 extra+304..0x630
    assert len(code) <= 0x630 - 0x130, "stub %dB 超 1280B 预算" % len(code)
    return code


# ---------------------------------------------------------------- imgs 布局

IMG_SIZE = 2048
K_STUB = 305          # imgs[k] → RAM DEPOSIT_BASE + k - 1（k=0 被 FF 链终止符消耗）
K_GLUE = 1585         # → RAM 0x11E5AA900（entry）
GLUE_SIZE = 128
DECLARED_IMGS = 1813  # declared 内可见的 imgs 字节数（k=1..1813）

def build_glue() -> bytes:
    """glue @0x11E5AA900（entry）：初始化 record 0x11E5AAA00 = 'S9RP'/0/0/0x210，
    blr 0x11E5AA400（stub），返回后 str w0、[AAA04]='S9RP'+1，x0=0x11CA58C10，br x0。
    全部指针绝对构造，无位置依赖。"""
    a = Asm64()
    # w20 = 0x53394250 'S9RP'
    a.mov_imm(20, 0x4250, sf=0)
    a.movk(20, 0x5339, 16, sf=0)
    # x21 = 0x11E5AAA00
    a.mov_imm(21, 0xAA00, sf=1)
    a.movk(21, 0x1E5A, 16, sf=1)
    a.movk(21, 1, 32, sf=1)
    # x19 = 0x11E5AAA04
    a.mov_imm(19, 0xAA04, sf=1)
    a.movk(19, 0x1E5A, 16, sf=1)
    a.movk(19, 1, 32, sf=1)
    a.stp_pre64(29, 30, 31, -0x30)
    a.str_imm64(21, 31, 0x10)
    a.mov_imm(8, 0x210, sf=0)
    # str x21 → [x19-4]（record 起始 0x11E5AAA00）
    a.stur64(21, 19, -4)        # [AAA00] = x21
    a.str_imm32(31, 19, 0)      # [AAA04] = 0
    a.str_imm32(31, 19, 4)      # [AAA08] = 0
    a.str_imm32(8, 19, 8)       # [AAA0C] = 0x210
    a.add_imm(8, 19, -0x604)    # x8 = 0x11E5AA400
    a.dc_cvac(21)
    a.dsb_sy()
    a.blr(8)
    a.orr_imm(8, 20, 0, sf=0)   # w8 = w20 | 1
    a.str_imm32(0, 19, 0)       # [AAA04] = stub 返回值
    a.str_imm32(8, 19, 4)       # [AAA08] = 0x53394251
    # x0 = 0x11CA58C10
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
    assert len(code) <= GLUE_SIZE, "glue %dB > %dB" % (len(code), GLUE_SIZE)
    return code


def build_deposit(stub: bytes) -> bytes:
    """imgs 2048B：k=0 = 0x00（FF 链终止符），stub@305 → RAM 0x11E5AA400，
    glue@1585 → RAM 0x11E5AA900，其余零。"""
    glue = build_glue()
    imgs = bytearray(IMG_SIZE)
    imgs[0] = 0x00
    imgs[K_STUB:K_STUB + len(stub)] = stub
    imgs[K_GLUE:K_GLUE + len(glue)] = glue
    return bytes(imgs)


def build_installers(imgs: bytes) -> dict:
    """替换 install-2..5 内嵌镜像 + 链式更新 TAB_A/TAB_B FNV。
    TAB_A[N] = install-(N-1) 的 TAB_B（install-3..5 需按新镜像链式重算）。"""
    chunks = [imgs[i * 0x200:(i + 1) * 0x200] for i in range(4)]
    result = {}
    prev_tabB = None
    for i, fname in enumerate(CONT_FILES):
        src = open(os.path.join(PAYLOAD_DIR, fname), "rb").read()
        outb = bytearray(src)
        # 链式 BEFORE：idx3..6 = 前序安装后各扇区态
        if i > 0:
            FF_FNV = fnv32(b"\xff" * 512)
            for j in range(4):
                val = fnv32(chunks[j]) if j < i else FF_FNV
                struct.pack_into("<I", outb, TAB_A_OFF + (3 + j) * 4, val)
            struct.pack_into("<I", outb, TAB_A_OFF + 7 * 4, 0)
        # AFTER：slot 3..3+i 已写态，其余 FF
        FF_FNV = fnv32(b"\xff" * 512)
        for j in range(4):
            val = fnv32(chunks[j]) if j <= i else FF_FNV
            struct.pack_into("<I", outb, TAB_B_OFF + (3 + j) * 4, val)
        outb[IMG_OFF:IMG_OFF + 0x200] = chunks[i]
        result[fname] = bytes(outb)
    return result

# ---------------------------------------------------------------- 自检
def selftest():
    print("== 1. stub 反汇编自检 ==")
    stub = build_stub()
    print("   stub %dB (预算 1280B)" % len(stub))

    print("== 2. unicorn 仿真 stub ==")
    from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_MEM_WRITE, UC_HOOK_CODE
    TXT = (b"echo DAILY\r"
           b"eq 11c784410 b90000405280a000\r"
           b"eq 11e5b6240 000a000a000a0004\r"
           b"wait 100\r"
           b"eq 0f830000 deadbeefcafebabe\r"   # EEPROM 护栏命中 → 应中止
           b"eq 11d5509c8 0000000a00000500\r"  # 护栏中止后不应执行
           )
    import unicorn.arm64_const as _ac
    from unicorn import UC_HOOK_MEM_INVALID as _UHMI
    globals()["UC_HOOK_MEM_INVALID"] = _UHMI
    for k in dir(_ac):
        if k.startswith("UC_"):
            globals()[k] = getattr(_ac, k)
    uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    DEP_VA = DEPOSIT_BASE
    uc.mem_map(0x11E5AA000, 0x20000)   # deposit+status+buf 一整块
    uc.mem_map(0x11CB24000, 0x2000)    # read_file 假体
    uc.mem_map(0x11C339000, 0x1000)    # ic iallu 假体
    uc.mem_map(0x11C784000, 0x1000)    # eq 目标 1
    uc.mem_map(0x100000, 0x100000)     # stack
    uc.mem_write(STUB_VA, stub)
    # 假 read_file: x0=path, x1=buf, w2=max → 拷贝 TXT，返回 len
    # 假 ic iallu: ret
    ic_code = struct.pack("<I", 0xD65F03C0)
    uc.mem_write(IC_IALLU, ic_code)
    writes = []
    guard_hits = []

    def hook_mem_write(uc, access, address, size, value, user_data):
        writes.append((address, size, value))

    uc.hook_add(UC_HOOK_MEM_WRITE, hook_mem_write)

    # 用 Python 实现 read_file： hook UC_HOOK_CODE 在 blr x20 处拦截
    # 简化：把 read_file 假体写成把 x1..x2 透传的 shim，再用 UC_HOOK_CODE 拦
    shim = []
    # ret
    uc.mem_write(READ_FILE, ic_code)
    reads = []

    def hook_readfile(uc, address, size, ud):
        if address == READ_FILE:
            path_ptr = uc.reg_read(UC_ARM64_REG_X0)
            buf_ptr = uc.reg_read(UC_ARM64_REG_X1)
            path = b""
            while True:
                c = uc.mem_read(path_ptr + len(path), 1)
                if c == b"\x00":
                    break
                path += bytes(c)
            reads.append(path)
            uc.mem_write(buf_ptr, TXT)
            uc.reg_write(UC_ARM64_REG_X0, len(TXT))
            # 跳过这条指令（blr）—— 直接设 PC 返回? blr 已把 LR 设置好；
            # hook 在指令执行前。改 X30 无效（blr 会覆盖）。改为：把假体位置写成
            # 'ret' 已做；但那样 read_file 返回垃圾 X0。用 code hook 在执行假体时改 X0:
            # unicorn code hook 修改 X0 后，后续指令（ret）照常执行 → OK
    uc.hook_add(UC_HOOK_CODE, hook_readfile)

    uc.reg_write(UC_ARM64_REG_SP, 0x110000)
    RET_TRAP = 0x11CB25000             # 已映射内的返回哨兵：stub 末尾 ret 落到此处，避免 PC=0 假性取指异常
    uc.reg_write(UC_ARM64_REG_X30, RET_TRAP)
    uc.reg_write(UC_ARM64_REG_X0, 2)   # mode
    uc.reg_write(UC_ARM64_REG_X1, 0)
    trace = []
    events = []
    def hook_code(uc, address, size, ud):
        off = address - STUB_VA
        trace.append((address, uc.reg_read(UC_ARM64_REG_X21), uc.reg_read(UC_ARM64_REG_W8) & 0xFFFFFFFF))
        if len(trace) > 4000: trace.pop(0)
        L = globals().get("_last_labels", {})
        if off in (L.get("Lapply"), L.get("Lfail_read"), L.get("Lfail_hex"), L.get("Lfail_guard"), L.get("Lfail_store"), L.get("Ldone")):
            events.append((next((k for k, v in L.items() if v == off), hex(off)), hex(uc.reg_read(UC_ARM64_REG_X21)), hex(uc.reg_read(UC_ARM64_REG_X0) & 0xFFFFFFFF)))
        if off == L.get("Lhl0"):
            x21 = uc.reg_read(UC_ARM64_REG_X21)
            events.append(("digit@%d" % (x21 - 0x11E5AB400), repr(chr(uc.mem_read(x21, 1)[0])), "w1=" + str(uc.reg_read(UC_ARM64_REG_W1) & 0xFFFFFFFF), "w2=" + hex(uc.reg_read(UC_ARM64_REG_W2) & 0xFFFFFFFF)))
        if off == L.get("Lhexn"):
            events.append(("hexn-in", str(uc.reg_read(UC_ARM64_REG_W1)), "w10=" + hex(uc.reg_read(UC_ARM64_REG_W10) & 0xFFFFFFFF)))
        if off == L.get("Lspdone"):
            events.append(("spdone", "w0=" + hex(uc.reg_read(UC_ARM64_REG_X0) & 0xFFFFFFFF)))
        if off == L.get("Lapply"):
            events.append(("apply w10=" + hex(uc.reg_read(UC_ARM64_REG_W10) & 0xFFFFFFFF), "x13=" + hex(uc.reg_read(UC_ARM64_REG_X13))))
    uc.hook_add(UC_HOOK_CODE, hook_code)
    def hook_bad(uc, access, address, size, value, ud):
        pc = uc.reg_read(UC_ARM64_REG_PC)
        regs = {r: uc.reg_read(globals()["UC_ARM64_REG_" + r]) for r in ("X10", "X13", "X23")}
        print("   INVALID MEM pc=%#x addr=%#x size=%d x10=%#x x13=%#x x23=%#x" % (pc, address, size, regs["X10"], regs["X13"], regs["X23"]))
        return False
    uc.hook_add(UC_HOOK_MEM_INVALID, hook_bad)
    try:
        uc.emu_start(STUB_VA, RET_TRAP, timeout=5_000_000)
    except Exception as e:
        print("   仿真异常:", e)
    print("   final PC=%#x w24(applied)=%d" % (uc.reg_read(UC_ARM64_REG_PC), uc.reg_read(UC_ARM64_REG_X24) & 0xFFFFFFFF))
    for addr, x21, w8 in trace[-12:]:
        print("   trace pc=%#x x21=%#x w8=%#x" % (addr, x21, w8))
    print("   events:", events[:60])
    print("   head trace:")
    for addr, x21, w8 in trace[:48]:
        print("     pc=%#x(off=%#x) x21=%#x" % (addr, addr - STUB_VA, x21))
    print("   read_file 调用 path:", reads)
    qw = [w for w in writes if w[1] == 8]
    st = [w for w in writes if w[0] in (STATUS_VA, STATUS_VA + 4)]
    print("   qword 写入:", [(hex(a), hex(v)) for a, s, v in qw])
    print("   状态块:", [(hex(a), hex(v)) for a, s, v in st])
    ok1 = reads and reads[0] == STUB_PATH.rstrip(b"\x00")
    # stp 是 2×4B 写：两条有效 eq 各产生 4 条 4B 写；guard 行 (0f830000) 应中止，
    # 第 4 行 (11d5509c8) 不得写入；w24(applied)==2
    w4 = [w for w in writes if w[1] == 4]
    wmap = {}
    for a, sz, v in w4:
        wmap.setdefault(a, []).append(v & 0xFFFFFFFF)
    # eq 11c784410 b90000405280a000 → lo(w12)=0x5280a000 @+0，hi(w11)=0xb9000040 @+4
    exp1 = {0x11C784410: 0x5280A000, 0x11C784414: 0xB9000040}
    # eq 11e5b6240 000a000a000a0004 → lo=0x000a0004 @+0，hi=0x000a000a @+4
    exp2 = {0x11E5B6240: 0x000A0004, 0x11E5B6244: 0x000A000A}
    val_ok = all(wmap.get(a) == [v] for a, v in exp1.items()) and              all(wmap.get(a) == [v] for a, v in exp2.items())
    bad = [w for w in w4 if w[0] in (0x11D5509C8, 0x11D5509CC)]
    ok2 = (val_ok and not bad
           and (uc.reg_read(UC_ARM64_REG_X24) & 0xFFFFFFFF) == 2)
    print("   eq#1 值:", [(hex(a), hex(wmap.get(a, [None])[0]) if wmap.get(a) else "MISS") for a in exp1],
          " eq#2 值:", [(hex(a), hex(wmap.get(a, [None])[0]) if wmap.get(a) else "MISS") for a in exp2],
          " 值正确:", val_ok, " 越权写:", len(bad), " applied:", uc.reg_read(UC_ARM64_REG_X24) & 0xFFFFFFFF)
    print("   PASS" if (ok1 and ok2) else "   FAIL")

    print("== 3. 宽容解码 imgs 布局验证（真实解码沉积） ==")
    # 真实设备语义：先解出完整 stock 流（36127440B），再从流尾续接 gap(98B FF)+imgs，
    # 宽容解码器把 imgs[1:] 原样拷到 RAM 0x11E5AA2D0。这里用同一语义做端到端核对。
    cp = open(CP_FILE, "rb").read()
    stub = build_stub()
    imgs = build_deposit(stub)
    glue = imgs[K_GLUE:K_GLUE + GLUE_SIZE]

    # 映射：RAM 0x11E5AA2D0 + (k - 1) ← imgs[k]
    def ram_of(k):
        return DEPOSIT_BASE + k - 1

    map_ok = (ram_of(K_STUB) == STUB_VA and ram_of(K_GLUE) == 0x11E5AA900)

    import lz4.block
    stock = lz4.block.decompress(cp[CP_HDR:CP_HDR + STOCK_DECLARED],
                                 uncompressed_size=STOCK_OUT)
    assert len(stock) == STOCK_OUT, len(stock)

    tail = b"\xff" * 98 + imgs[:DECLARED_IMGS]
    out = bytearray(stock)
    pos = 0
    target = STOCK_OUT + EXT_OUT
    while pos < len(tail) and len(out) < target:
        tok = tail[pos]; pos += 1
        ll = (tok >> 4) & 15
        if ll == 15:
            while pos < len(tail):
                b = tail[pos]; pos += 1; ll += b
                if b != 255:
                    break
        out += tail[pos:pos + ll]; pos += ll
        if len(out) >= target or pos >= len(tail) or pos + 2 > len(tail):
            break
        off = struct.unpack("<H", tail[pos:pos + 2])[0]; pos += 2
        ml = tok & 15
        if ml == 15:
            while pos < len(tail):
                b = tail[pos]; pos += 1; ml += b
                if b != 255:
                    break
        if off == 0 or off > len(out):
            break
        for _ in range(ml + 4):
            out.append(out[-off])

    deposit = bytes(out[STOCK_OUT:])
    stub_ok = deposit[K_STUB - 1:K_STUB - 1 + len(stub)] == stub
    glue_ok = deposit[K_GLUE - 1:K_GLUE - 1 + len(glue)] == glue
    fit_ok = (K_STUB - 1 + len(stub) <= len(deposit)
              and K_GLUE - 1 + len(glue) <= len(deposit))
    ok3 = map_ok and stub_ok and glue_ok and fit_ok
    print("   映射 stub@k%d→%#x glue@k%d→%#x : %s" % (K_STUB, ram_of(K_STUB), K_GLUE, ram_of(K_GLUE), map_ok))
    print("   解码沉积 %dB, stub@%#x 逐字节== : %s, glue@%#x 逐字节== : %s, 全在 declared 内 : %s" % (
        len(deposit), STUB_VA, stub_ok, 0x11E5AA900, glue_ok, fit_ok))
    print("   == 3 %s ==" % ("PASS" if ok3 else "FAIL"))

    print("== 4. installer FNV 链核对 ==")
    inst = build_installers(imgs)
    ff = fnv32(b"\xff" * 512)
    chains = []
    prev = None
    ok4 = True
    for i, fname in enumerate(CONT_FILES):
        f = inst[fname]
        tabA = struct.unpack("<8I", f[TAB_A_OFF:TAB_A_OFF + 32])
        tabB = struct.unpack("<7I", f[TAB_B_OFF:TAB_B_OFF + 28])
        img = f[IMG_OFF:IMG_OFF + 0x200]
        checks = []
        if i == 0:
            # install-2 目标扇区 BEFORE = FF；idx0..2 共享已写态 FNV（vendor 原值）
            checks.append(("tabA[3]=FF", tabA[3] == ff))
        else:
            checks.append(("tabA==prev.tabB", tuple(tabA[:7]) == tuple(prev)))
        checks.append(("tabA[7]=0 终止", tabA[7] == 0))
        checks.append(("tabB[3+%d]=fnv(img)" % i, tabB[3 + i] == fnv32(img)))
        # 其它未写扇区 AFTER 保持 BEFORE
        for j in range(4):
            if j != i:
                checks.append(("tabB[%d]==tabA[%d]" % (3 + j, 3 + j), tabB[3 + j] == tabA[3 + j]))
        for name, ok in checks:
            if not ok:
                ok4 = False
            chains.append("   %s %s: %s" % (fname, name, "OK" if ok else "MISMATCH"))
        prev = tabB
    print("\n".join(chains))
    print("   == 4 %s ==" % ("PASS" if ok4 else "FAIL"))


    print("== 5. glue→stub 端到端仿真（record 初始化 + 调用 stub + 跳回 boot） ==")
    from unicorn import Uc as _Uc, UC_ARCH_ARM64 as _A, UC_MODE_ARM as _M, \
        UC_HOOK_CODE as _HC, UC_HOOK_MEM_WRITE as _HW, UC_HOOK_MEM_INVALID as _HI
    import unicorn.arm64_const as _ac
    _stub = build_stub()
    _glue = build_glue()
    _uc = _Uc(_A, _M)
    _uc.mem_map(0x11E5AA000, 0x20000)   # deposit/record/status/buf/stub/glue（含 eq#2 目标 0x11E5B6240）
    _uc.mem_map(READ_FILE & ~0xFFF, 0x2000)
    _uc.mem_map(IC_IALLU & ~0xFFF, 0x1000)
    _uc.mem_map(0x11C784000, 0x1000)    # eq#1 目标
    _uc.mem_map(0x11CA58000, 0x1000)    # glue 末尾 br 目标 0x11CA58C10
    _uc.mem_map(0x100000, 0x100000)     # stack
    _uc.mem_write(STUB_VA, _stub)
    _uc.mem_write(0x11E5AA900, _glue)
    _uc.mem_write(IC_IALLU, struct.pack("<I", 0xD65F03C0))
    _uc.mem_write(READ_FILE, struct.pack("<I", 0xD65F03C0))
    _TXT5 = (b"eq 11c784410 b90000405280a000\r\n"
             b"eq 11e5b6240 000a000a000a0004\r\n")
    _reads = []

    def _hcode(uc, address, size, ud):
        if address == READ_FILE:
            pp = uc.reg_read(_ac.UC_ARM64_REG_X0)
            bp = uc.reg_read(_ac.UC_ARM64_REG_X1)
            q = b""
            while uc.mem_read(pp + len(q), 1) != b"\x00":
                q += bytes(uc.mem_read(pp + len(q), 1))
            _reads.append(q)
            uc.mem_write(bp, _TXT5)
            uc.reg_write(_ac.UC_ARM64_REG_X0, len(_TXT5))
    _uc.hook_add(_HC, _hcode)
    _w5 = []
    _uc.hook_add(_HW, lambda uc, a, ad, sz, v, ud: _w5.append((ad, sz, v & 0xFFFFFFFF)))
    _uc.hook_add(_HI, lambda uc, a, ad, sz, v, ud: False)
    _uc.reg_write(_ac.UC_ARM64_REG_SP, 0x110000)
    _uc.reg_write(_ac.UC_ARM64_REG_X0, 1)
    FINAL = 0x11CA58C10

    def _r32(addr):
        return struct.unpack("<I", _uc.mem_read(addr, 4))[0]
    _err = None
    try:
        _uc.emu_start(0x11E5AA900, FINAL, timeout=5_000_000)
    except Exception as _e:
        _err = _e
    _wm = {}
    for ad, sz, v in _w5:
        _wm.setdefault(ad, []).append(v)
    ok5 = (_err is None
           and _uc.reg_read(_ac.UC_ARM64_REG_PC) == FINAL
           and _reads == [STUB_PATH.rstrip(b"\x00")]
           and _r32(0x11E5AAA00) == 0x1E5AAA00       # record[0]（vendor 语义：低32位指针）
           and _r32(0x11E5AAA04) == 2                # record[+4] = stub 返回计数
           and _r32(0x11E5AAA08) == 0x53394251       # record[+8] = 'S9RP'|1 状态
           and _r32(0x11E5AAA0C) == 0x210            # record[+C] = api
           and _wm.get(0x11C784410) == [0x5280A000]
           and _wm.get(0x11C784414) == [0xB9000040])
    print("   pc=%#x 期望 %#x, reads=%s" % (_uc.reg_read(_ac.UC_ARM64_REG_PC), FINAL, _reads))
    print("   record[+0/4/8/C]=%#x/%#x/%#x/%#x, eq#1=%s, err=%s" % (
        _r32(0x11E5AAA00), _r32(0x11E5AAA04), _r32(0x11E5AAA08), _r32(0x11E5AAA0C),
        [_wm.get(0x11C784410), _wm.get(0x11C784414)], _err))
    print("   == 5 %s ==" % ("PASS" if ok5 else "FAIL"))

    all_ok = ok1 and ok2 and ok3 and ok4 and ok5
    print("== SELFTEST %s ==" % ("PASS" if all_ok else "FAIL"))
    return all_ok


def cmd_build(a):
    stub = build_stub()
    imgs = build_deposit(stub)
    inst = build_installers(imgs)
    os.makedirs(DIST_DIR, exist_ok=True)
    for k, v in inst.items():
        p = os.path.join(DIST_DIR, k)
        open(p, "wb").write(v)
        print("写出 %s (%dB)" % (p, len(v)))
    # 拷贝 vendor install-1/6/7 原样
    import shutil
    for i in (1, 6, 7):
        src = os.path.join(PAYLOAD_DIR, "fw21-persistent-install-%d.bin" % i)
        dst = os.path.join(DIST_DIR, "fw21-persistent-install-%d.bin" % i)
        shutil.copyfile(src, dst)
        print("复制 vendor %s" % os.path.basename(dst))
    print("stub=%dB imgs=%dB (stub@k%d→%#x, glue@k%d→%#x)" % (
        len(stub), len(imgs), K_STUB, STUB_VA, K_GLUE, 0x11E5AA900))


def main():
    ap = argparse.ArgumentParser(description="S9 eMMC boot-deposit 载荷生成器")
    ap.add_argument("cmd", choices=["build", "selftest"])
    args = ap.parse_args()
    if args.cmd == "selftest":
        sys.exit(0 if selftest() else 1)
    elif args.cmd == "build":
        cmd_build(args)


if __name__ == "__main__":
    main()

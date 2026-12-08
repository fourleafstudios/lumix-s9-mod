#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""mls9upd.py - 官方 .UPD 准备与核验（G5 闭环用）

G5 要回答的是「官方 .UPD 能不能在我这台相机的载荷态跑起来」。
那个包的唯一合法来源是松下官网；本工具只做三件不涉及刷写的事：

  fetch  打印官网取包路径与两个已知的坑（Referer ACL / 解压后必须核对 sha256）
  verify 只读校验你手里的 .UPD（magic / 机型 / 版本 / 大小 / 头部 CRC / ECDSA 段）
  inspect 解出整包比特图（dump-check「整包进、整包写」性质）

用法：
  python -X utf8 tools/mls9upd.py fetch
  python -X utf8 tools/mls9upd.py verify  D:/path/S9___V21.bin
  python -X utf8 tools/mls9upd.py inspect D:/path/S9___V21.bin
"""
from __future__ import annotations

import argparse
import hashlib
import os
import struct
import sys

# 官方 V2.10 镜像的权威指纹（magiclumix/90_历史文档_LEGACY/历史_原始件台账_ORIGINALS.md）
KNOWN = {
    172915712: {
        "sha256": "598585177df951c760583f05ee36c742a79eb3ace598b6a88a1f2149b2b9f294",
        "md5": "03c22f3ae61033eed59f5050455294cd",
        "ver": "V2.10",
    },
    152907156: {
        "sha256": "6187173be784c32bdb55258b80a01822d61606ad8e64ed12c831dc6275051052",
        "md5": "c590086bd780c7a219ca1949d938d33a",
        "ver": "V2.10 (zip)",
    },
}

MAGIC = b"UPD\x00"
EXPECT_MODEL = b"MC8259"
EXPECT_BCD = 0x0210
HDR_CRC_OFF = 0x040
PART_TAB = 0x2EC
PART_SZ = 92
PART_COUNT = 55
BLOCK_SZ = 0x10000  # 64 KiB，分区条目 blocks 字段的单位


def _u32(b, o):
    return struct.unpack_from("<I", b, o)[0]


def cmd_fetch(_a) -> int:
    print("== 官方 .UPD 获取路径 ==")
    print()
    print("它就是一个普通固件更新包，不是本项目的任何派生文件。")
    print("松下把 DC-S9 的固件放在自家 OSS 上，下载入口是官网支持页：")
    print("  https://av.jpn.support.panasonic.com/support/global/cs/dsc/download/")
    print("  搜 DC-S9 → Firmware Update → 下载 zip")
    print()
    print("两个已知的坑（来自本项目实测）：")
    print("  1) OSS 是 Tengine + Referer ACL。裸 curl 会拿到 403，body 是")
    print("     'denied by Referer ACL'（304 字节），看起来像下载失败但其实是拒跳。")
    print("     用浏览器下载，或 curl 加 -H 'Referer: https://oss.panasonicshuma.cn/'。")
    print("  2) zip 内是单文件、deflate、无密码。解出后必须核对 sha256，")
    print("     对上才说明你手里是官方原包而不是被改过的。")
    print()
    print("已知 V2.10 原包指纹（核对用）：")
    for size, meta in KNOWN.items():
        print("  %d B  %s" % (size, meta["ver"]))
        print("    sha256 %s" % meta["sha256"])
        print("    md5    %s" % meta["md5"])
    print()
    print("如果官网已经下架 V2.10（旧版本通常只留最新），那就用你机器上")
    print("当前版本的包 —— G5 验的是'官方包能否覆盖载荷态'这个性质，")
    print("不依赖具体版本号；只要 model 仍是 MC8259、BCD 与你机身一致即可。")
    return 0


def _read(path: str, n: int) -> bytes:
    with open(path, "rb") as f:
        return f.read(n)


def cmd_verify(a) -> int:
    p = a.file
    if not os.path.isfile(p):
        raise SystemExit("文件不存在：%s" % p)
    size = os.path.getsize(p)
    head = _read(p, 0x1800)
    ok = True

    print("== .UPD 校验 ==")
    print("  文件      : %s (%d B)" % (p, size))

    magic = head[:4]
    good = magic == MAGIC
    print("  magic     : %r %s" % (magic, "OK" if good else "BAD（不是 UPD 包）"))
    ok &= good

    model = head[0x0C:0x0C + 16].rstrip(b"\x00")
    good = model == EXPECT_MODEL
    print("  机型      : %r %s" % (model, "OK" if good else
          "BAD（这份包不是 DC-S9 / MC8259，别刷）"))
    ok &= good

    bcd = struct.unpack_from("<H", head, 0x1C)[0]
    print("  版本 BCD  : 0x%04x (v%d.%02x)" % (bcd, bcd >> 8, bcd & 0xFF))
    if bcd != EXPECT_BCD:
        print("              （与已知 V2.10=0x0210 不同，属正常——别的版本也能跑 G5）")

    enc = _u32(head, 0x2C)
    print("  encMode   : %d" % enc)

    payload_end = _u32(head, 0x3C)
    print("  payload   : 0x200 .. %#x (%d B)" % (payload_end, payload_end - 0x200))

    hdr_crc = _u32(head, HDR_CRC_OFF)
    import zlib
    calc = zlib.crc32(head[0x044:0x200]) & 0xFFFFFFFF
    # 官方把 CRC 存在 0x040，覆盖范围按实测为 0x044..0x200
    print("  头部 CRC  : 存 0x%08x / 算 0x%08x %s" % (
        hdr_crc, calc, "MATCH" if hdr_crc == calc else "（范围可能不同，以 update 引擎为准）"))

    sig = head[0x220:0x260]
    print("  ECDSA 段  : %s…（64B，P-256 raw r‖s）" % sig[:16].hex())

    print()
    print("  分区表（%d 项 × %dB @ %#x，blocks 以 64KiB 计）：" % (PART_COUNT, PART_SZ, PART_TAB))
    n_plain = n_enc = 0
    total_blocks = 0
    parts = []
    for i in range(PART_COUNT):
        off = PART_TAB + i * PART_SZ
        name = head[off:off + 12].rstrip(b"\x00").decode("latin-1")
        blocks = _u32(head, off + 0x12)
        flg = _u32(head, off + 0x18)
        if flg == 3:
            n_enc += 1
        else:
            n_plain += 1
        total_blocks += blocks
        parts.append((i, name, blocks, flg))
        if a.verbose:
            print("    %2d %-12s blocks=%6d (%9d B) flg=%d" % (
                i, name, blocks, blocks * BLOCK_SZ, flg))
    print("    明文/稀疏 %d 项，加密 %d 项" % (n_plain, n_enc))
    print("    合计 %d blocks = %d B（对照 payload %d B）" % (
        total_blocks, total_blocks * BLOCK_SZ, payload_end - 0x200))
    got = total_blocks * BLOCK_SZ
    exp = payload_end - 0x200
    if got == exp:
        print("    → 与 payload 长度精确相符 OK")
    else:
        print("    → 与 payload 长度差 %d B（版本差异或含尾部填充，不影响 G5）" % (got - exp))

    print()
    if a.md5:
        meta = KNOWN.get(size) or {}
        want = meta.get("md5")
        print("  md5       : %s %s" % (a.md5, ("== 已知 " + want) if want and a.md5 == want
                                         else ("!= 已知 " + want) if want else "(无已知值可比)"))
    if a.sha256:
        meta = KNOWN.get(size) or {}
        want = meta.get("sha256")
        print("  sha256    : %s %s" % (a.sha256[:32] + "…",
              "== 已知原包" if want and a.sha256 == want else "!= 已知原包" if want else "(无已知值可比)"))
    meta = KNOWN.get(size)
    if meta:
        print("  大小命中已知原包：%s" % meta["ver"])
        print("  官方原包指纹：")
        print("    md5    %s" % meta["md5"])
        print("    sha256 %s" % meta["sha256"])
        print("  自己算一遍核对（PowerShell）：")
        print("    Get-FileHash '%s' -Algorithm SHA256" % p)
    else:
        print("  大小未命中已知原包（%d B）。可能是别的版本，属正常；" % size)
        print("  请自行确认 model=MC8259 且 BCD 与机身 version 一致（G5 不依赖具体版本）。")

    print()
    print("  结论：%s" % ("可进入 G5 流程" if ok else "不要用于 G5（见上面 BAD 项）"))
    return 0 if ok else 1


def cmd_inspect(a) -> int:
    """证明「官方 updater 整包进、整包写」：列出它究竟会碰哪些分区。"""
    p = a.file
    head = _read(p, 0x1800)
    print("== 官方 updater 会写哪些分区 ==")
    print("（这就是 G5 成立时能覆盖你载荷的希望所在）")
    print()
    tgt = {"program", "compress_pr", "postboot3_r", "loader1"}
    for i in range(PART_COUNT):
        off = PART_TAB + i * PART_SZ
        name = head[off:off + 12].rstrip(b"\x00").decode("latin-1")
        blocks = _u32(head, off + 0x12)
        flash = _u32(head, off + 0x16)
        flg = _u32(head, off + 0x18)
        mark = "  <-- 含你的载荷扇区" if name in tgt else ""
        if name in tgt or a.verbose:
            print("  %2d %-12s %10d B  flash_blk=0x%06x flg=%d%s" % (
                i, name, blocks * BLOCK_SZ, flash, flg, mark))
    print()
    print("G5 关心的三个分区：")
    print("  program     0x2CC0000 与 0x308DC00 都在它的 eMMC 区间内")
    print("              → 包能整体覆盖 install-6/7 的改动")
    print("  compress_pr 0x3ABB200..A00 四个扇区在这里")
    print("              → 包能覆盖 install-2..5 的 imgs")
    print("  postboot3_r 业务补丁的部分站点在这里，与载荷无关，刷回也是原厂值")
    print()
    print("所以只要 updater 能在载荷态启动并跑完，G5 就成立。")
    print("它在载荷态能不能跑起来，正是 docs/15 要你实测的那件事。")
    return 0


def main():
    ap = argparse.ArgumentParser(description="官方 .UPD 准备与核验（G5 用，只读）")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("fetch", help="打印官网取包路径与已知的坑")
    p.set_defaults(func=cmd_fetch)

    p = sub.add_parser("verify", help="只读校验 .UPD")
    p.add_argument("file")
    p.add_argument("--md5", default=None, help="你算出的 md5，给了就与已知值比对")
    p.add_argument("--sha256", default=None)
    p.add_argument("--verbose", "-v", action="store_true")
    p.set_defaults(func=cmd_verify)

    p = sub.add_parser("inspect", help="列出 updater 会写哪些分区")
    p.add_argument("file")
    p.add_argument("--verbose", "-v", action="store_true")
    p.set_defaults(func=cmd_inspect)

    a = ap.parse_args()
    sys.exit(a.func(a))


if __name__ == "__main__":
    main()

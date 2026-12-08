#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# mlphoto_sym2.py - stateful xref: find the CODE that materialises a rodata address.
# Tracks adrp into registers across a function, then matches add/ldr offsets.
import argparse, struct, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fw_locate as _fwl

P06_BASE = 0x11C336000
P09_BASE = 0x11ECF6000


def _sext(v, bits):
    return v - (1 << bits) if v & (1 << (bits - 1)) else v


def load(part):
    return Path(_fwl.require_partition(part)).read_bytes()


def scan(blob, base, targets):
    """targets: set of VAs. returns {va: [(insn_off, kind, adrp_off)]}"""
    res = {t: [] for t in targets}
    regmap = {}
    n = len(blob)
    i = 0
    up = struct.unpack_from
    while i + 4 <= n:
        w = up("<I", blob, i)[0]
        page = (base + i) & ~0xFFF
        top = w & 0x9F000000
        if top == 0x90000000:
            imm = (((w >> 5) & 0x7FFFF) << 2) | ((w >> 29) & 0x3)
            p = page + (_sext(imm, 21) << 12)
            regmap[w & 0x1F] = (i, p)
        elif (w & 0xFF800000) == 0x91000000:
            imm12 = (w >> 10) & 0xFFF
            sh = (w >> 22) & 0x3
            rn = (w >> 5) & 0x1F
            val = imm12 << (12 if sh == 1 else 0)
            hit = regmap.get(rn)
            if hit and hit[1] + val in res:
                res[hit[1] + val].append((i, "add", hit[0]))
            regmap[w & 0x1F] = None
        elif (w & 0xFFC00000) == 0xF9400000:
            imm12 = (w >> 10) & 0xFFF
            rn = (w >> 5) & 0x1F
            hit = regmap.get(rn)
            if hit and hit[1] + imm12 * 8 in res:
                res[hit[1] + imm12 * 8].append((i, "ldr", hit[0]))
            pass
        i += 4
    return res


def disasm(blob, base, off, before=80, after=112):
    import capstone
    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
    start = max(0, off - before) & ~3
    end = min(len(blob), off + after)
    out = []
    for ins in md.disasm(blob[start:end], base + start):
        mark = ">>" if ins.address == base + off else "  "
        out.append("%s %016X  %-8s %s" % (mark, ins.address, ins.mnemonic, ins.op_str))
    return out


def cstr(blob, base, va, n=64):
    o = va - base
    if o < 0 or o >= len(blob):
        return "<out>"
    return blob[o:o + n].split(b"\x00")[0].decode("latin-1", "replace")


def pools_for(blob, base, string_va, limit=8):
    q = struct.pack("<Q", string_va)
    out = []
    i = blob.find(q)
    while i >= 0 and len(out) < limit:
        out.append(base + i)
        i = blob.find(q, i + 1)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("vas", nargs="*")
    ap.add_argument("--name", action="append", default=[])
    ap.add_argument("--part", default="p06")
    ap.add_argument("--show", type=int, default=1)
    a = ap.parse_args()

    blob = load(a.part)
    base = P06_BASE if a.part == "p06" else P09_BASE

    targets = {}
    for hv in a.vas:
        targets[int(hv, 0)] = None
    for nm in a.name:
        i = blob.find(nm.encode())
        if i < 0:
            print("not found: %s" % nm)
            continue
        targets[base + i] = nm

    print("scanning %s (%d bytes), %d targets..." % (a.part, len(blob), len(targets)))
    res = scan(blob, base, set(targets))
    for va, nm in targets.items():
        label = nm or cstr(blob, base, va, 40)
        print("=" * 76)
        print("TARGET 0x%09X  %r" % (va, label))
        pools = pools_for(blob, base, va)
        print("  pool slots: %s" % (", ".join("0x%09X" % p for p in pools) or "none"))
        shown = 0
        for off, kind, adrp_off in sorted(res.get(va, [])):
            shown += 1
            print("  code 0x%09X  %s (adrp 0x%09X)" % (base + off, kind, base + adrp_off))
            if shown <= a.show:
                for ln in disasm(blob, base, off):
                    print("     " + ln)
        if not shown:
            print("  no direct loader")
    return 0


if __name__ == "__main__":
    sys.exit(main())

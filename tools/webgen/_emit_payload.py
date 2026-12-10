#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""_emit_payload.py - dump every write op of the S9 patch builders to JSON for the web loaders.

Single source of truth stays in tools/: this script only serialises what
mlprores.py and mls9txt.py already emit, so the browser never re-derives an
address or a patch word by hand.

Output schema 10 (see dist_web/payload.js for the decoder contract).

    python tools/webgen/_emit_payload.py --out dist_web/payload.js

Groups
    0  prores422   WebUSB step 1 + WebSerial step 2, smart dispatcher hook (RAM only)
    1  native      ProRes / All-Intra menu gates + 0% NR (SD-card text scripts, serial)
    2  modes       15 verified shooting modes (SD-card text scripts, serial)
"""
import argparse
import base64
import json
import os
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)

import mlprores as mp       # noqa: E402
import mls9txt              # noqa: E402
import mlmode_s9            # noqa: E402

HIGH = 0x100000000
LO = lambda x: x & 0xFFFFFFFF                                    # noqa: E731


# ---------------------------------------------------------------- helpers

def ops_from_asm(blob, base_va):
    """Split an assembled blob into (va, 8-byte qword) writes; zero padding dropped."""
    out = []
    for off in range(0, len(blob), 8):
        q = blob[off:off + 8]
        if len(q) < 8:
            q = q + b"\x00" * (8 - len(q))
        if q == b"\x00" * 8:
            continue
        out.append((base_va + off, struct.unpack("<Q", q)[0], "q"))
    return out


def ops_from_text(lines):
    """Parse eq/ed lines produced by mls9txt builders."""
    out = []
    for ln in lines:
        p = ln.split()
        if len(p) != 3 or p[0] not in ("eq", "ed"):
            continue
        va = int(p[1], 16)
        if p[0] == "eq":
            if len(p[2]) != 16:
                raise AssertionError("eq value not 16 hex: %r" % ln)
            out.append((va, int(p[2], 16), "q"))
        else:
            if len(p[2]) != 8:
                raise AssertionError("ed value not 8 hex: %r" % ln)
            out.append((va, int(p[2], 16), "d"))
    return out


def pack_ops(ops, ctl=None, deps=()):
    """Serialise a write list into the compact schema-10 module form."""
    addr, kind, val = [], [], []
    for va, w, k in ops:
        addr.append(LO(va))
        kind.append(k)
        val.append("%016x" % w if k == "q" else "%08x" % (w & 0xFFFFFFFF))
    m = {"a": addr, "o": "".join(kind), "v": "".join(val)}
    if ctl is not None:
        m["ctl"] = [LO(ctl[0]), LO(ctl[1])]
    if deps:
        m["deps"] = list(deps)
    return m


# ---------------------------------------------------------------- groups

PRO_MAP = [
    (12, "FHD 1920x1080"),
    (11, "UHD 4K 3840x2160"),
    (7, "C4K 4096x2160"),
    (23, "DCI 2K 2048x1080"),
]
SLOT_NAMES = ["59.94p", "50p", "29.97p", "25p", "23.98p", "24p"]


def emit_prores(args):
    """Smart ProRes hook, installed at CODE_VA with its CTL block right behind it."""
    code_va = mp.CODE_VA                     # 0x11E5AA400
    ctl_va = mp.CTL_VA                       # 0x11E5AA580
    disp = mp.build_dispatcher(code_va=code_va, ctl_va=ctl_va)
    hook_q = mp.build_hook_qword(code_va=code_va)

    ops = ops_from_asm(disp, code_va)
    # The hook site: single qword swap, bl <code_va>; original first insn kept.
    ops.append((mp.HOOK_ADDR, hook_q, "q"))
    # CTL block: magic / level / force_mode / res_mask, telemetry zeroed.
    cb = mp.build_ctl_bytes(level=args.default_level, force_mode=0, res_mask=mp.DEFAULT_RES_MASK)
    for i in range(0, len(cb), 8):
        ops.append((ctl_va + i, struct.unpack("<Q", cb[i:i + 8])[0], "q"))

    if not args.no_4k:
        ops.append((mp.PRORES4K_QADDR, mp.PRORES4K_NOP_QWORD, "q"))

    assert code_va + len(disp) <= ctl_va, "dispatcher overruns its CTL block"
    assert ctl_va + 0x20 <= 0x11E5AA800, "CTL block collides with the fw21 loader mailbox"
    # Order matters on hardware: code first, then the hook that jumps into it,
    # then the CTL block the dispatcher reads, then the 4K gate.
    pro = pack_ops(ops, ctl=(ctl_va, ctl_va + 0x20))
    pro["cv"] = LO(code_va)
    pro["hook"] = LO(mp.HOOK_ADDR)
    pro["hookO"] = "%016x" % mp.ORIG_QWORD
    pro["q4k"] = LO(mp.PRORES4K_QADDR)
    pro["q4kO"] = "%016x" % mp.PRORES4K_ORIG_QWORD
    pro["mask"] = LO(mp.DEFAULT_RES_MASK)
    pro["lv"] = args.default_level
    pro["map"] = []
    for res_id, label in PRO_MAP:
        ent = None
        for r, ms, b422, bhq, _ in mp.RES_MAP:
            if r == res_id:
                ent = (r, ms, b422, bhq)
                break
        if ent is None:
            continue
        r, ms, b422, bhq = ent
        streams = []
        for slot, sname in enumerate(SLOT_NAMES):
            if slot < ms:
                continue
            streams.append({"s": sname, "m": b422 + slot - ms, "h": bhq + slot - ms})
        pro["map"].append({"r": r, "l": label, "st": streams})
    return pro


def emit_native(args):
    mods = {}
    builders = (
        ("S9_0B", mls9txt.build_s0b, "S0b native ProRes / All-Intra gates", ["S9_MENU"]),
        ("S9_MENU", mls9txt.build_menu, "S0b scratch menu table + 2 pointer flips", []),
        ("S9_NR0", mls9txt.build_s1, "S1 true 0% NR + 0% sharpening (28 sites)", []),
    )
    for name, fn, title, deps in builders:
        step = fn()
        ops = ops_from_text(step.lines)
        for va, _w, _k in ops:
            assert not (mls9txt.EEPROM_LO <= va <= mls9txt.EEPROM_HI), "EEPROM write 0x%x" % va
            mls9txt.check_writable(va, 8)
        m = pack_ops(ops, deps=deps)
        m["t"] = title
        m["f"] = name + ".TXT"
        mods[name] = m
    return mods


# 真机 PASS 的 4:2:2 档（按实拍证据排序）。其余 4:2:2 档仍在探索区，不得进入网页激活器。
EXTRA_422 = (
    'x422_4k_og_50p',    # P1057915: 3840x2160 50p yuv422p10le 199.5 Mbps (3:2 压入 16:9)
    'x422_4k_5994p',     # P1057925: 3840x2160 59.94p yuv422p10le 190.5 Mbps (等比裁切, OTHER 0)
)


# 未通过真机验证的档位不进入 web 激活器（用户 2026-12-10 要求）。
# 判定标准：只有实测「能录 + 能正常回放 + 画面干净」的档才列白名单。
WEB_EXCLUDE = {
    "3kcs237_120p",   # 能录能回放，但花屏/彩色噪点（裁切不在 ISP 合法画布表内）
    "3k240p",         # 触发 slot<->res_id 自洽校验，机身提示「请关闭相机重新打开」
    "fhd_240p",       # 240p 路线二，尚未真机确认
}


def emit_modes(args):
    mods = {}
    for key in sorted(mlmode_s9.MODES):
        if key in WEB_EXCLUDE:
            continue
        step = mls9txt.build_mode(key)
        ops = ops_from_text(step.lines)
        for va, _w, _k in ops:
            assert not (mls9txt.EEPROM_LO <= va <= mls9txt.EEPROM_HI), "EEPROM write 0x%x" % va
            mls9txt.check_writable(va, 8)
        m = pack_ops(ops)
        m["t"] = key
        m["f"] = step.name + ".TXT"
        mods[key] = m
    try:
        import mlmode_s9_422_exp
        for key in EXTRA_422:
            assert key in mlmode_s9_422_exp.EXPERIMENTAL_MODES, key
            step = mls9txt.build_mode(key)
            ops = ops_from_text(step.lines)
            for va, _w, _k in ops:
                assert not (mls9txt.EEPROM_LO <= va <= mls9txt.EEPROM_HI), "EEPROM write 0x%x" % va
                mls9txt.check_writable(va, 8)
            m = pack_ops(ops)
            m["t"] = key
            m["f"] = step.name + ".TXT"
            m["v2"] = 1
            mods[key] = m
    except ImportError:
        pass
    return mods


# ---------------------------------------------------------------- verify

def verify_single(mods, name, ref_lines):
    """Byte-compare our serialised module against mls9txt's own text output."""
    m = mods[name]
    pos = 0
    got = []
    for i, va in enumerate(m["a"]):
        c = m["o"][i]
        w = 16 if c == "q" else 8
        got.append((("eq " if c == "q" else "ed ") + ("%09x" % (va + HIGH)) + " " + m["v"][pos:pos + w]))
        pos += w
    assert pos == len(m["v"]), "%s value length %d != %d" % (name, len(m["v"]), pos)
    want = [ln for ln in ref_lines if ln[:2] in ("eq", "ed")]
    assert len(got) == len(want), "%s op count %d != %d" % (name, len(got), len(want))
    bad = [(i, a, b) for i, (a, b) in enumerate(zip(want, got)) if a != b]
    assert not bad, "%s first diff at %d: %r != %r" % (name, bad[0][0], bad[0][1], bad[0][2])
    return len(got)


def main():
    ap = argparse.ArgumentParser(description="Emit dist_web/payload.js for the browser loaders")
    ap.add_argument("--out", default=os.path.join(ROOT, "dist_web", "payload.js"))
    ap.add_argument("--default-level", type=int, default=1, choices=(1, 2))
    ap.add_argument("--no-4k", action="store_true", help="skip the 4K/C4K Bank-7 gate patch")
    ap.add_argument("--json", help="also dump the raw JSON here (debugging)")
    args = ap.parse_args()

    pro = emit_prores(args)
    nat = emit_native(args)
    mods = emit_modes(args)

    checks = 0
    for name, fn in (("S9_0B", mls9txt.build_s0b), ("S9_MENU", mls9txt.build_menu), ("S9_NR0", mls9txt.build_s1)):
        checks += verify_single(nat, name, fn().lines)
    for key in sorted(mlmode_s9.MODES):
        if key in WEB_EXCLUDE:
            continue
        checks += verify_single(mods, key, mls9txt.build_mode(key).lines)
    for key in EXTRA_422:
        if key in mods:
            checks += verify_single(mods, key, mls9txt.build_mode(key).lines)

    doc = {
        "schema": 10,
        "model": "DC-S9",
        "fw": "0210",
        "cps": mls9txt.CMDS_PER_SEC,
        "wr": [[LO(a), LO(b), nm] for a, b, nm in mls9txt.WRITE_RANGES],
        "ee": [LO(mls9txt.EEPROM_LO), LO(mls9txt.EEPROM_HI)],
        "g0": pro,
        "g1": nat,
        "g2": mods,
    }
    raw = json.dumps(doc, separators=(",", ":")).encode()
    c = zlib.compressobj(9, zlib.DEFLATED, -15)
    b64 = base64.b64encode(c.compress(raw) + c.flush()).decode()

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="\n") as f:
        f.write("/* LUMIX DC-S9 (FW 0210) payload, schema 10 -- generated by tools/webgen/_emit_payload.py\n")
        f.write("   Do not hand-edit: every address and patch word comes from mlprores.py / mls9txt.py.\n")
        f.write("   g0 prores422  dispatcher code + hook qword + CTL block  (RAM only, WebUSB + WebSerial)\n")
        f.write("   g1 native     S0b / menu table / NR0                   (SD text scripts, WebSerial)\n")
        f.write("   g2 modes      15 verified shooting modes               (SD text scripts, WebSerial)\n")
        f.write("   wr [[lo32,lo32,name]] writable windows, ee [lo32,lo32] EEPROM forbidden window\n")
        f.write("   module a:[addr lo32] o:'q'|'d' per op  v:'hex'  ctl:[lo32,lo32]  deps:[name]\n")
        f.write("   every address is lo32 only: the decoder adds 0x100000000 back. */\n")
        f.write('window.S9_PAYLOAD = "%s";\n' % b64)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            f.write(json.dumps(doc, indent=1))

    nops = len(pro["a"]) + sum(len(m["a"]) for m in nat.values()) + sum(len(m["a"]) for m in mods.values())
    print("wrote %s" % args.out)
    print("  groups   prores422=%d ops  native=%d mods  modes=%d mods"
          % (len(pro["a"]), len(nat), len(mods)))
    print("  total    %d ops, json %d B, b64 %d B" % (nops, len(raw), len(b64)))
    print("  verified %d module(s) byte-identical to mls9txt (%d ops)" % (len(nat) + len(mods), checks))


if __name__ == "__main__":
    main()

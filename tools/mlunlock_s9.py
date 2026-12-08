#!/usr/bin/env python3
"""
mlunlock_s9.py — DC-S9 (MC8259 FW 0210) 100% RAM-only Native Menu & Rec-Limit Unlocker.

Two independent, reversible volatile RAM features verified directly against DC-S9 FW 0210
(P05 program + P06 compress_pr + P09 postboot3_r), inspired by LoredCast/lightbulb B23:

  1. Native On-Camera RTOS Menu Unlock (`--feature menu` / `prores-menu` / `alli-menu`):
     DC-S9 uses ONE unified 12B-stride master menu table at 0x10FA00FB0 (142 stock rows,
     already containing ALL 42 ProRes 422 / 422 HQ entries!), referenced by ONLY TWO P06
     pointers (0x11C44BA70 menu builder & 0x11C93F298 whitelist validator):
       - ProRes 422/HQ (42 native menu entries):
         * 0x10F9FEF20 (Rec File Format slot 0): 0x000B (MP4 Lite) -> 0x0009 (ProRes)
         * 0x11C99E7D0 (fmt==9 ProRes SizeGate): cmp w0, #4 -> cmp w0, #8
         * 0x11C99E7F8 (alt SizeGate):           cmp w0, #4 -> cmp w0, #8
         * 0x11F0ED7FC (P09 Preset4 Bank-7):     csel -> nop (enables 4K/C4K ProRes)
       - All-Intra 200-800 Mbps (43 verified 10-bit 4:2:2 H.264 All-I modes):
         * Copies 142 stock rows from 0x10FA00FB0 + appends 43 verified All-I rows + 0xFFFF
           terminator into safe scratch RAM 0x11E5B4000 (2,232 bytes, strictly disjoint from
           mlprores 0x11E5AA400 / mlmodepin 0x11E5AE000 / mlmode_s9 0x11E5B6000).
         * Repoints 0x11C44BA70 & 0x11C93F298 -> 0x11E5B4000.
         * Raises both >799 Mbps gates: 0x11C99E810 & 0x11C9A06E0 (cmp w0, #799 -> #4095).

  2. Optional Recording Time Limit Override (`--feature reclimit`, reference only):
     Note: DC-S9 FW 0210 already natively exposes menu item 0x711B (0x116529B8D) to disable
     the 10/15/20-minute recording limit. Kept only as an optional force-override reference.

Safety:
  - 100% RAM-only (zero flash, zero EEPROM; never touches 0x10F810000..0x10F9163FF).
  - Uses mlprores.py proven COMx transport (mp._open_console / _cmd / _dq_bytes / _eq_bytes).
  - Strict preflight stock-check before writing + full readback verification.
  - Battery pull / reboot restores 100% stock firmware automatically.

Usage:
  python -X utf8 10_工具_CODE/mlunlock_s9.py selftest
  python -X utf8 10_工具_CODE/mlunlock_s9.py plan --feature menu
  python -X utf8 10_工具_CODE/mlunlock_s9.py install --feature menu|prores-menu|alli-menu|reclimit|all [--port COM3] [--dry-run]
  python -X utf8 10_工具_CODE/mlunlock_s9.py restore --feature menu|prores-menu|alli-menu|reclimit|all [--port COM3]
  python -X utf8 10_工具_CODE/mlunlock_s9.py status [--port COM3]
"""

from __future__ import annotations

import argparse
import struct
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import fw_locate as _fwl  # type: ignore
import mlprores as mp  # type: ignore

P05_PATH = _fwl.find_partition("p05") or (ROOT / "firmware" / "分区05_主程序_program.bin")
P06_PATH = _fwl.find_partition("p06") or (ROOT / "firmware" / "分区06_压缩主程序LZ4解压_compress_pr_unpacked.bin")
P09_PATH = _fwl.find_partition("p09") or (ROOT / "firmware" / "分区09_启动后3副本_postboot3_r.bin")

P05_BASE = 0x10F925E00
P06_BASE = 0x11C336000
P09_BASE = 0x11ECF6000

EEPROM_LO = 0x10F810000
EEPROM_HI = 0x10F9163FF

SCRATCH_MENU_VA = 0x11E5B4000
SCRATCH_MENU_MAX = 0x11E5B5FFF

FEATURES = ("menu", "prores-menu", "alli-menu", "reclimit", "all")

RECLIM_PATCHES = [
    ("reclim_359999", 0x11C8BB26C, 0x1A810000, 0x2A0103E0, "csel w0,w0,w1,eq -> mov w0,w1 (always 359,999s)"),
    ("reclim_bypass", 0x11C8BB28C, 0x350000E0, 0xD503201F, "cbnz w0,#0x11c8bb2a8 -> nop (skip 1799/600/900/1200s)"),
]

PRORES_FMT_SLOT_VA = 0x10F9FEF20
PRORES_FMT_STOCK_Q = 0x000000000004000B
PRORES_FMT_PATCH_Q = 0x0000000000040009

PRORES_MENU_CODE_PATCHES = [
    ("prores_sizegate_fmt9", 0x11C99E7D0, 0x7100101F, 0x7100201F, "cmp w0,#4 -> cmp w0,#8 (fmt==9 ProRes C4K/3.3K)"),
    ("prores_sizegate_alt",  0x11C99E7F8, 0x7100101F, 0x7100201F, "cmp w0,#4 -> cmp w0,#8 (alt size gate)"),
    ("prores_bank7_4k",      0x11F0ED7FC, 0x1A800021, 0xD503201F, "P09 Preset4 csel -> nop (4K/C4K Bank-7 RAM fix)"),
]

STOCK_MENU_TABLE_VA = 0x10FA00FB0
STOCK_MENU_COUNT = 142
QID_DESC_TABLE_VA = 0x10FA54D28
MENU_PTR_BUILDER_VA = 0x11C44BA70
MENU_PTR_WL_VA      = 0x11C93F298

ALLI_GATE_PATCHES = [
    ("alli_rate_gate_1", 0x11C99E810, 0x710C7C1F, 0x713FFC1F, "cmp w0,#799 -> cmp w0,#4095 (menu gate)"),
    ("alli_rate_gate_2", 0x11C9A06E0, 0x710C7C1F, 0x713FFC1F, "cmp w0,#799 -> cmp w0,#4095 (rec gate)"),
]

ALLI_APPEND_ROWS: List[Tuple[int, int, str]] = [
    (0x009A, 0, "C4K 59.94p 800M All-I"), (0x009B, 1, "C4K 50.00p 800M All-I"),
    (0x009C, 2, "C4K 48.00p 800M All-I"), (0x009D, 0, "C4K 47.95p 800M All-I"),
    (0x009E, 0, "C4K 59.94p 600M All-I"), (0x009F, 1, "C4K 50.00p 600M All-I"),
    (0x00A0, 2, "C4K 48.00p 600M All-I"), (0x00A1, 0, "C4K 47.95p 600M All-I"),
    (0x00A2, 0, "C4K 29.97p 400M All-I"), (0x00A3, 1, "C4K 25.00p 400M All-I"),
    (0x00AF, 0, "C4K 23.98p 400M All-I"), (0x00B1, 2, "C4K 24.00p 400M All-I"),
    (0x00BD, 0, "4K 59.94p 800M All-I"),  (0x00BE, 1, "4K 50.00p 800M All-I"),
    (0x00BF, 2, "4K 48.00p 800M All-I"),  (0x00C0, 0, "4K 47.95p 800M All-I"),
    (0x00C1, 0, "4K 59.94p 600M All-I"),  (0x00C2, 1, "4K 50.00p 600M All-I"),
    (0x00C3, 2, "4K 48.00p 600M All-I"),  (0x00C4, 0, "4K 47.95p 600M All-I"),
    (0x00C9, 0, "4K 29.97p 400M All-I"),  (0x00CA, 1, "4K 25.00p 400M All-I"),
    (0x00D3, 0, "4K 23.98p 400M All-I"),  (0x00D6, 2, "4K 24.00p 400M All-I"),
    (0x00DF, 0, "3.3K 29.97p 400M All-I"), (0x021B, 1, "3.3K 25.00p 400M All-I"),
    (0x00E2, 0, "3.3K 23.98p 400M All-I"), (0x00E5, 2, "3.3K 24.00p 400M All-I"),
    (0x0175, 0, "FHD 119.88p 400M All-I"), (0x0109, 1, "FHD 100.00p 400M All-I"),
    (0x0108, 2, "FHD 96.00p 400M All-I"),  (0x010A, 0, "FHD 95.90p 400M All-I"),
    (0x0105, 0, "FHD HFR-16 800M All-I"),  (0x0106, 1, "FHD HFR-15 800M All-I"),
    (0x0107, 0, "FHD HFR-14 800M All-I"),
    (0x00ED, 0, "FHD 59.94p 200M All-I"),  (0x00EE, 1, "FHD 50.00p 200M All-I"),
    (0x010B, 2, "FHD 48.00p 200M All-I"),  (0x010C, 0, "FHD 47.95p 200M All-I"),
    (0x0115, 0, "FHD 29.97p 200M All-I"),  (0x0116, 1, "FHD 25.00p 200M All-I"),
    (0x011B, 0, "FHD 23.98p 200M All-I"),  (0x011E, 2, "FHD 24.00p 200M All-I"),
]


def _read_u32_img(va: int, p05: bytes, p06: bytes, p09: bytes) -> int:
    if P05_BASE <= va < P05_BASE + len(p05):
        return struct.unpack_from("<I", p05, va - P05_BASE)[0]
    if P06_BASE <= va < P06_BASE + len(p06):
        return struct.unpack_from("<I", p06, va - P06_BASE)[0]
    if P09_BASE <= va < P09_BASE + len(p09):
        return struct.unpack_from("<I", p09, va - P09_BASE)[0]
    raise ValueError(f"VA 0x{va:09x} not in P05/P06/P09")


def _read_u64_img(va: int, p05: bytes, p06: bytes, p09: bytes) -> int:
    if P05_BASE <= va < P05_BASE + len(p05):
        return struct.unpack_from("<Q", p05, va - P05_BASE)[0]
    if P06_BASE <= va < P06_BASE + len(p06):
        return struct.unpack_from("<Q", p06, va - P06_BASE)[0]
    if P09_BASE <= va < P09_BASE + len(p09):
        return struct.unpack_from("<Q", p09, va - P09_BASE)[0]
    raise ValueError(f"VA 0x{va:09x} not in P05/P06/P09")


def _build_expanded_menu_bytes(p05: bytes) -> bytes:
    off = STOCK_MENU_TABLE_VA - P05_BASE
    stock_blob = p05[off : off + STOCK_MENU_COUNT * 12]
    term = struct.unpack_from("<I", p05, off + STOCK_MENU_COUNT * 12)[0]
    if (term & 0xFFFF) != 0xFFFF:
        raise ValueError(f"Expected 0xFFFF terminator at idx {STOCK_MENU_COUNT}, got 0x{term:08x}")
    buf = bytearray(stock_blob)
    for qid, freq, _ in ALLI_APPEND_ROWS:
        buf += struct.pack("<III", qid, 6, freq)
    buf += struct.pack("<III", 0x0000FFFF, 0, 0)
    # Pad to 16-byte boundary for fast 16B dq batch readback
    if len(buf) % 16 != 0:
        buf += b"\x00" * (16 - (len(buf) % 16))
    return bytes(buf)


def build_plan(feature: str) -> Tuple[Optional[bytes], List[Tuple[int, int, int, str]]]:
    """
    Return (scratch_menu_blob_or_None, fw_qword_ops) where each fw op is
    (aligned_va, stock_q, patch_q, label), ordered safely so pointers are switched LAST
    on install and restored FIRST on restore.
    """
    p05 = P05_PATH.read_bytes()
    p06 = P06_PATH.read_bytes()
    p09 = P09_PATH.read_bytes()

    want_reclim = feature in ("reclimit", "all")
    want_prores = feature in ("menu", "prores-menu", "all")
    want_alli   = feature in ("menu", "alli-menu", "all")

    u32_ops: Dict[int, Tuple[int, int, str]] = {}

    def add_u32_list(plist):
        for name, va, stock, patch, _ in plist:
            u32_ops[va] = (stock, patch, name)

    if want_reclim:
        add_u32_list(RECLIM_PATCHES)
    if want_prores:
        add_u32_list(PRORES_MENU_CODE_PATCHES)
    if want_alli:
        add_u32_list(ALLI_GATE_PATCHES)

    aligned_map: Dict[int, Tuple[int, int, List[str]]] = {}
    for va, (stk32, pat32, name) in sorted(u32_ops.items()):
        base = va & ~7
        hi = (va & 4) != 0
        if base not in aligned_map:
            cur_stk = _read_u64_img(base, p05, p06, p09)
            aligned_map[base] = (cur_stk, cur_stk, [])
        cur_stk, cur_pat, names = aligned_map[base]
        if hi:
            cur_pat = (cur_pat & 0x00000000FFFFFFFF) | ((pat32 & 0xFFFFFFFF) << 32)
        else:
            cur_pat = (cur_pat & 0xFFFFFFFF00000000) | (pat32 & 0xFFFFFFFF)
        names.append(name)
        aligned_map[base] = (cur_stk, cur_pat, names)

    fw_ops: List[Tuple[int, int, int, str]] = []
    for base, (stk_q, pat_q, names) in sorted(aligned_map.items()):
        fw_ops.append((base, stk_q, pat_q, "+".join(names)))

    if want_prores:
        fw_ops.append((PRORES_FMT_SLOT_VA, PRORES_FMT_STOCK_Q, PRORES_FMT_PATCH_Q, "prores_fmt_slot"))

    scratch_blob: Optional[bytes] = None
    if want_alli:
        scratch_blob = _build_expanded_menu_bytes(p05)
        assert SCRATCH_MENU_VA + len(scratch_blob) - 1 <= SCRATCH_MENU_MAX
        # Pointers LAST so install flips them atomically after scratch table is verified,
        # and restore (reversed) flips them back FIRST!
        fw_ops.append((MENU_PTR_BUILDER_VA, STOCK_MENU_TABLE_VA, SCRATCH_MENU_VA, "menu_ptr_builder"))
        fw_ops.append((MENU_PTR_WL_VA,      STOCK_MENU_TABLE_VA, SCRATCH_MENU_VA, "menu_ptr_wl"))

    for va, _, _, label in fw_ops:
        if va & 7:
            raise AssertionError(f"Unaligned write 0x{va:09x} ({label})")
        if EEPROM_LO <= va <= EEPROM_HI:
            raise AssertionError(f"FORBIDDEN EEPROM write 0x{va:09x} ({label})")
    return scratch_blob, fw_ops


def cmd_selftest() -> int:
    print("=== mlunlock_s9.py selftest (DC-S9 FW 0210 P05+P06+P09) ===")
    p05 = P05_PATH.read_bytes()
    p06 = P06_PATH.read_bytes()
    p09 = P09_PATH.read_bytes()

    ok = 0
    fail = 0

    def chk(cond: bool, msg: str) -> None:
        nonlocal ok, fail
        if cond:
            ok += 1
        else:
            fail += 1
            print(f"  [FAIL] {msg}")

    for grp_name, plist in [
        ("reclimit", RECLIM_PATCHES),
        ("prores-menu", PRORES_MENU_CODE_PATCHES),
        ("alli-menu", ALLI_GATE_PATCHES),
    ]:
        for name, va, stock, patch, _ in plist:
            got = _read_u32_img(va, p05, p06, p09)
            chk(got == stock, f"{grp_name}/{name} @0x{va:09x}: expected 0x{stock:08x}, got 0x{got:08x}")

    chk(_read_u64_img(PRORES_FMT_SLOT_VA, p05, p06, p09) == PRORES_FMT_STOCK_Q, "PRORES_FMT_SLOT stock")
    chk(_read_u64_img(MENU_PTR_BUILDER_VA, p05, p06, p09) == STOCK_MENU_TABLE_VA, "MENU_PTR_BUILDER stock")
    chk(_read_u64_img(MENU_PTR_WL_VA, p05, p06, p09) == STOCK_MENU_TABLE_VA, "MENU_PTR_WL stock")

    # Verify ONLY TWO references to 0x10FA00FB0 in P06
    needle = struct.pack("<Q", STOCK_MENU_TABLE_VA)
    refs = []
    pos = 0
    while True:
        i = p06.find(needle, pos)
        if i < 0:
            break
        refs.append(P06_BASE + i)
        pos = i + 1
    chk(refs == [MENU_PTR_BUILDER_VA, MENU_PTR_WL_VA], f"Unexpected 0x10FA00FB0 refs: {[hex(r) for r in refs]}")

    menu_off = STOCK_MENU_TABLE_VA - P05_BASE
    stock_qids = set()
    prores_cnt = 0
    for i in range(STOCK_MENU_COUNT):
        q, f, _ = struct.unpack_from("<III", p05, menu_off + i * 12)
        stock_qids.add(q)
        if f == 9:
            prores_cnt += 1
    chk(prores_cnt == 42, f"Expected 42 native ProRes rows, got {prores_cnt}")

    modes661 = {}
    for i in range(661):
        o = 0x1CD1370 + i * 60
        mid = struct.unpack_from("<I", p06, o)[0]
        modes661[mid] = (struct.unpack_from("<I", p06, o + 0x14)[0], struct.unpack_from("<I", p06, o + 0x1C)[0])

    qdescs = {}
    o = QID_DESC_TABLE_VA - P05_BASE
    while True:
        v = struct.unpack_from("<12I", p05, o)
        if v[0] == 0x8243:
            break
        qdescs[v[0]] = v
        o += 0x30

    seen_alli = set()
    for qid, freq, label in ALLI_APPEND_ROWS:
        chk(qid not in stock_qids, f"All-I QID 0x{qid:04x} ({label}) already in stock")
        chk(qid not in seen_alli, f"Duplicate All-I QID 0x{qid:04x}")
        seen_alli.add(qid)
        chk(qid in qdescs, f"All-I QID 0x{qid:04x} missing from descriptor table")
        if qid in qdescs:
            v = qdescs[qid]
            chk(v[1] == 6 and v[6] == 0, f"All-I QID 0x{qid:04x} fmt={v[1]} f6={v[6]}")
            chk(v[10] in modes661 and modes661[v[10]] == (2, 1), f"All-I QID 0x{qid:04x} mode not H264 10b All-I")

    for feat in FEATURES:
        blob, fw_ops = build_plan(feat)
        chk(len(fw_ops) > 0, f"Empty fw_ops for {feat}")
        if feat in ("menu", "alli-menu", "all"):
            chk(blob is not None and len(blob) % 16 == 0, f"Invalid menu blob for {feat}")

    try:
        import capstone  # type: ignore
        md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
        for plist in (RECLIM_PATCHES, PRORES_MENU_CODE_PATCHES, ALLI_GATE_PATCHES):
            for name, va, stock, patch, _ in plist:
                chk(len(list(md.disasm(struct.pack("<I", patch), va))) == 1, f"Capstone fail {name}")
    except ImportError:
        pass

    print(f"  Checks: {ok} PASS / {fail} FAIL (42 native ProRes + {len(ALLI_APPEND_ROWS)} verified All-I + 2-insn RecLimit)")
    if fail == 0:
        print("SELFTEST PASS")
        return 0
    return 1


def _check_camera(c, port: str) -> None:
    mp._cmd(c, "", 0.4)
    ver = mp._cmd(c, "version", 0.8)
    if "DC-S9" not in ver or "0210" not in ver:
        raise RuntimeError(f"Camera identity check failed on {port}: {ver!r}")


def _dq_qword(c, va: int) -> int:
    return struct.unpack("<Q", mp._dq_bytes(c, va, 8))[0]


def _eq_qword(c, va: int, val: int) -> None:
    mp._eq_bytes(c, va, struct.pack("<Q", val))


def cmd_plan(feature: str) -> int:
    blob, fw_ops = build_plan(feature)
    print(f"=== mlunlock_s9.py plan: feature={feature} ({len(fw_ops)} FW qwords"
          + (f" + {len(blob)}B scratch menu @0x{SCRATCH_MENU_VA:09x}" if blob else "") + ") ===")
    for va, stk, pat, lbl in fw_ops:
        print(f"  0x{va:09x}: 0x{stk:016x} -> 0x{pat:016x}   # {lbl}")
    return 0


def cmd_install(feature: str, port_arg: Optional[str], dry_run: bool) -> int:
    blob, fw_ops = build_plan(feature)
    if dry_run:
        return cmd_plan(feature)

    c, port = mp._open_console(port_arg)
    try:
        _check_camera(c, port)
        # 1. Strict preflight on all FW qwords before writing anything
        live_fw = []
        for va, stk, pat, lbl in fw_ops:
            cur = _dq_qword(c, va)
            if cur not in (stk, pat):
                raise RuntimeError(f"Preflight mismatch @0x{va:09x} ({lbl}): live=0x{cur:016x}, stock=0x{stk:016x}")
            live_fw.append((va, stk, pat, lbl, cur))

        # 2. Write & batch-verify expanded scratch menu table BEFORE flipping pointers
        if blob is not None:
            nq = len(blob) // 8
            print(f"[{port}] Writing expanded master menu table ({len(blob)} B / {nq} qwords -> 0x{SCRATCH_MENU_VA:09x})...")
            for off in range(0, len(blob), 8):
                q = struct.unpack_from("<Q", blob, off)[0]
                _eq_qword(c, SCRATCH_MENU_VA + off, q)
                if ((off // 8) + 1) % 70 == 0 or off + 8 == len(blob):
                    print(f"  menu_tbl write: {(off // 8) + 1}/{nq} qwords")
            print(f"[{port}] Batch-verifying scratch menu table (16B dq chunks)...")
            rb = mp._dq_bytes(c, SCRATCH_MENU_VA, len(blob))
            if rb != blob:
                raise RuntimeError("Scratch menu table readback mismatch! Pointers NOT flipped.")
            print(f"  menu_tbl verified 100% ({len(blob)}/{len(blob)} B OK).")

        # 3. Apply FW qwords (pointers are at the end of fw_ops)
        written = 0
        for va, stk, pat, lbl, cur in live_fw:
            if cur == pat:
                print(f"  [SKIP] 0x{va:09x} already PATCHED ({lbl})")
                continue
            _eq_qword(c, va, pat)
            rb = _dq_qword(c, va)
            if rb != pat:
                raise RuntimeError(f"Readback mismatch @0x{va:09x} ({lbl}): wrote 0x{pat:016x}, got 0x{rb:016x}")
            print(f"  [SET ] 0x{va:09x} -> 0x{pat:016x} ({lbl})")
            written += 1

        print(f"[{port}] mlunlock_s9 feature='{feature}' INSTALLED & VERIFIED ({written} FW qwords written, 100% RAM-only).")
        if feature in ("menu", "prores-menu", "alli-menu", "all"):
            print("TIP: Toggle Rec File Format or System Frequency once in camera menu to refresh the UI list!")
        return 0
    finally:
        c.close()


def cmd_restore(feature: str, port_arg: Optional[str]) -> int:
    _, fw_ops = build_plan(feature)
    c, port = mp._open_console(port_arg)
    try:
        _check_camera(c, port)
        restored = 0
        # Reversed order: restores menu pointers FIRST before reverting gates
        for va, stk, pat, lbl in reversed(fw_ops):
            cur = _dq_qword(c, va)
            if cur == stk:
                continue
            _eq_qword(c, va, stk)
            rb = _dq_qword(c, va)
            if rb != stk:
                raise RuntimeError(f"Restore mismatch @0x{va:09x} ({lbl}): got 0x{rb:016x}, exp 0x{stk:016x}")
            print(f"  [RST ] 0x{va:09x} -> 0x{stk:016x} ({lbl})")
            restored += 1
        print(f"[{port}] mlunlock_s9 feature='{feature}' RESTORED TO STOCK ({restored} qwords restored).")
        return 0
    finally:
        c.close()


def cmd_status(port_arg: Optional[str]) -> int:
    _, fw_ops = build_plan("all")
    c, port = mp._open_console(port_arg)
    try:
        _check_camera(c, port)
        print(f"=== mlunlock_s9.py status ({port}) ===")
        for va, stk, pat, lbl in fw_ops:
            cur = _dq_qword(c, va)
            st = "PATCHED" if cur == pat else ("STOCK" if cur == stk else "OTHER")
            print(f"  [{st:7s}] 0x{va:09x} = 0x{cur:016x}  ({lbl})")
        return 0
    finally:
        c.close()


def main() -> int:
    ap = argparse.ArgumentParser(description="DC-S9 FW 0210 RAM-only Native Menu & Rec-Limit Unlocker")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("selftest")
    p_plan = sub.add_parser("plan")
    p_plan.add_argument("--feature", choices=FEATURES, default="menu")
    p_in = sub.add_parser("install")
    p_in.add_argument("--feature", choices=FEATURES, default="menu")
    p_in.add_argument("--port", default=None)
    p_in.add_argument("--dry-run", action="store_true")
    p_rs = sub.add_parser("restore")
    p_rs.add_argument("--feature", choices=FEATURES, default="menu")
    p_rs.add_argument("--port", default=None)
    p_st = sub.add_parser("status")
    p_st.add_argument("--port", default=None)
    args = ap.parse_args()

    if args.cmd == "selftest":
        return cmd_selftest()
    if args.cmd == "plan":
        return cmd_plan(args.feature)
    if args.cmd == "install":
        return cmd_install(args.feature, args.port, args.dry_run)
    if args.cmd == "restore":
        return cmd_restore(args.feature, args.port)
    if args.cmd == "status":
        return cmd_status(args.port)
    return 1


if __name__ == "__main__":
    sys.exit(main())

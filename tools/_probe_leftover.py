"""列出 E6 复位后仍为补丁值的 qword（只读，不写相机）。"""
import sys, os, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'experimental_hfr_120p_untested', 'tools'))
import mlmode_s9 as base
import mlmode_s9_hfr_exp as mexp
import mlprores as mp

_, p06, _, p09 = base._load_bins()
info = mexp.MODES["3k169_120p_h374"]
ops = info["build"](False)
qwords = base._compile_qwords(ops, p06, p09)
print("E6 qword 总数 = %d" % len(qwords))

c, port = mp._open_console("COM3")
base._check_camera(c, port)
left = []
for qva, stk, pat, is_scr in qwords:
    try:
        cur = struct.unpack("<Q", mp._dq_bytes(c, qva, 8))[0]
    except OSError as e:
        left.append((qva, None, stk, pat, "READ-FAIL %s" % e))
        continue
    if cur == pat and cur != stk:
        left.append((qva, cur, stk, pat, "仍为补丁值"))
print("仍为补丁值的 = %d" % len([x for x in left if x[1] is not None]))
for qva, cur, stk, pat, note in left:
    print("  0x%09X cur=%s stock=0x%016X pat=0x%016X  %s" % (
        qva, ("0x%016X" % cur) if cur is not None else "-", stk, pat, note))

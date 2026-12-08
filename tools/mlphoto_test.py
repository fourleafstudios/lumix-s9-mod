#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""mlphoto_test.py — Track F 真机 rec_test 通道封装 (DC-S9 debug shell over COMx).

原理：DC-S9 调试 shell 的 rec_test <N> 直接调用工厂自检拍摄管线，内含被隐藏的拍照计算模式：
  2 normal_still / 3 multi_expo / 8 hdr_still / 5 sh_burst / 15 hrs / 19 lighten blend ...
即 T1(hdr_still/multi_expo) **无需固件补丁**，shell 即有入口。本工具封装为可复现调用。

重要：REC_TEST 走单线程 DTQ，一次进程只跑一条测试；多条会互相吞指令。
      每条用独立连接 + 排空，跑完读 sfwinfo 计数。若长时间无回显=线程忙，需断电重开。

用法:
  python -X utf8 tools/mlphoto_test.py list
  python -X utf8 tools/mlphoto_test.py run hdr_still [COM3]
  python -X utf8 tools/mlphoto_test.py raw 3 [COM3]      # 直接跑 rec_test 3
"""
import sys, os, time, re
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import mlprores as mp

# feature -> (rec_test number, sub args string, 说明)
FEATURE_TEST = {
    "normal_still":  ("2",  "",    "普通静止照 (对照)"),
    "multi_expo":    ("3",  "",    "多重曝光 (T1 真隐藏)"),
    "hdr_still":     ("8",  "",    "HDR Still 合成 (T1 真隐藏)"),
    "sh_burst":      ("5",  "1",   "预连拍 sh_burst pre"),
    "hrs":           ("15", "1",   "高分辨率合成 HRS (手持)"),
    "lighten_blend": ("19", "1",   "Live Composite 增亮混合 (IPU)"),
    "ss_aperture":   ("10", "",    "快门/光圈预览"),
}

def _drain(c, secs, quiet_break=0.9):
    t0 = time.time(); out = b""
    while time.time() - t0 < secs:
        ch = c.read(timeout=0.2, idle=0.1)
        if ch: out += ch
        else:
            if out and time.time() - t0 > quiet_break: break
    return out.decode("utf-8", "replace")

def _counts(c):
    d = {}
    try:
        r = mp._cmd(c, "sfwinfo", 0.8)
    except Exception as e:
        return {"err": type(e).__name__ + ": " + str(e)}
    for k in ("ProcCount","JpegRecProcCount","RawRecProcCount","AllocatedStorageMediaCount"):
        m = re.search(k + r"=(\d+)", r); d[k] = m.group(1) if m else "?"
    return d

def _open(port):
    c, p = mp._open_console(port)
    mp._cmd(c, "", 0.4)
    ver = mp._cmd(c, "version", 0.8)
    if "DC-S9" not in ver or "0210" not in ver:
        raise SystemExit("camera identity check failed on %s: %r" % (p, ver))
    return c, p

def cmd_list():
    print("DC-S9 rec_test 通道 (T1 隐藏拍照入口):")
    for name, (num, sub, desc) in FEATURE_TEST.items():
        print("  %-14s rec_test %s %-2s  %s" % (name, num, sub, desc))
    print("\n完整 rec_test 清单: 2 normal_still / 3 multi_expo / 5 sh_burst / 8 hdr_still /")
    print("  9 rom_write(!) / 15 hrs / 17 raw开发 / 19 lighten blend / 20 mode_change ...")

def run_one(name_or_num, port, sub=None):
    if name_or_num in FEATURE_TEST:
        num, dsub, desc = FEATURE_TEST[name_or_num]
        sub = sub if sub is not None else dsub
    else:
        num, desc = name_or_num, "(raw)"
    cmd = "rec_test %s%s" % (num, (" " + sub) if sub else "")
    c, p = _open(port)
    try:
        print("[%s] %s — %s" % (p, cmd, desc))
        print("before:", _counts(c))
        _drain(c, 0.3)  # 清残
        try:
            mp._cmd(c, cmd, 0.8)
        except Exception as e:
            print("发送失败(线程忙/USB抖动):", type(e).__name__, e)
        log = _drain(c, 9.0)
        print("---- log ----")
        print(log[:1800] if log.strip() else "(无回显: REC_TEST 线程忙? 请断电重开相机后重试)")
        print("---- counts(测试后) ----")
        print(_counts(c))
        return log
    finally:
        try: c.close()
        except Exception: pass

def main():
    if len(sys.argv) < 2:
        print(__doc__); return 1
    sub = sys.argv[1]
    if sub == "list": return cmd_list() or 0
    if sub == "run":
        if len(sys.argv) < 3: print("need feature name"); return 1
        port = sys.argv[3] if len(sys.argv) > 3 else "COM3"
        run_one(sys.argv[2], port); return 0
    if sub == "raw":
        if len(sys.argv) < 3: print("need test number"); return 1
        port = sys.argv[3] if len(sys.argv) > 3 else "COM3"
        run_one(sys.argv[2], port); return 0
    print("unknown subcmd"); return 1

if __name__ == "__main__":
    sys.exit(main())

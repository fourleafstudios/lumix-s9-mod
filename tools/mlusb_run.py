# -*- coding: utf-8 -*-
"""mlusb_run.py - USB service-mode orchestrator (read-only stage 1).

Stage A: wait for DC-S9 service-mode enumeration (VID 04DA / PID 2370)
Stage B: mlservice.py probe (identity + RAM selector word 9340)
Stage C: if 9340 == 0 -> enable-console --confirm (RAM only), ask for replug
Stage D: wait for CDC console (VID 04DA / PID FFFE -> COMx)
Stage E: mlconsole.py probe (HJ Shell identity)
Stage F: read-only dq dump of the Track F target addresses + stock byte check
Nothing is written except RAM selector word 9340 (stage C, reversible).

Usage:  python -X utf8 tools\mlusb_run.py --wait 1200
"""
import argparse, os, re, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import mlusb

VID = 0x04DA
PID_SERVICE = 0x2370
PID_CONSOLE = 0xFFFE
PID_WPD = 0x2382

LOGPATH = os.path.join(ROOT, "tmp", "usb_run.log")
os.makedirs(os.path.dirname(LOGPATH), exist_ok=True)
_LOG = open(LOGPATH, "a", encoding="utf-8")


def log(m):
    line = "[%s] %s" % (time.strftime("%H:%M:%S"), m)
    print(line, flush=True)
    _LOG.write(line + "\n"); _LOG.flush()


def usb_devs():
    out = []
    try:
        for p in mlusb._interfaces(mlusb.USB_DEVICE_GUID):
            vp = mlusb._vid_pid(p)
            if vp and vp[0] == VID:
                out.append(vp[1])
    except Exception as e:
        log("enum error: %r" % (e,))
    return out


def com_ports():
    try:
        import winreg
        k = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DEVICEMAP\SERIALCOMM")
        out = []
        i = 0
        while True:
            try:
                name, val, _ = winreg.EnumValue(k, i)
            except OSError:
                break
            out.append((val, name)); i += 1
        return out
    except Exception:
        return []


def run(args, timeout=180):
    cmd = [sys.executable, "-X", "utf8"] + args
    log("RUN %s" % " ".join(args))
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=ROOT)
        txt = (r.stdout or "") + (r.stderr or "")
    except Exception as e:
        txt = "SUBPROC_ERR %r" % (e,)
    for ln in txt.strip().splitlines():
        log("  | " + ln)
    return txt


TARGETS = [
    ("vRecTest_TaskMain",            "0x11E3D3A70"),
    ("usage_rec_test",               "0x11E3D34C0"),
    ("vRecTest_StartTestNormalStill", "0x11E3D3378"),
    ("vRecTest_StartTestHrs",        "0x11E3D2390"),
    ("REC_TEST_TYPE_HDR",            "0x11E3D2179"),
    ("ce_imgpipe_hdr",               "0x11E4194E0"),
    ("IM_HDR_Init",                  "0x11E419D67"),
    ("M_HDR_EXPOSE_AUTO",            "0x11E3D21B4"),
    ("M_HDR_SAVE_ALL",               "0x11E3D21FA"),
    ("M_HDR_SAVE_HDR",               "0x11E3D226A"),
    ("FSHDRDCTL",                    "0x11E4E671F"),
    ("multi_expo",                   "0x11E3D3540"),
    ("hdr_still",                    "0x11E3D35D8"),
    ("lighten_blend",                "0x11E3D3760"),
    ("4K_PHOTO",                     "0x19C284F"),
    ("4KphotoMarking",               "0x19BCC51"),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wait", type=int, default=1200)
    ap.add_argument("--no-enable", action="store_true")
    a = ap.parse_args()

    log("=== USB service-mode run start (log: %s) ===" % LOGPATH)
    log("PIDs: service=0x%04X console=0x%04X wpd=0x%04X" % (PID_SERVICE, PID_CONSOLE, PID_WPD))
    log("HOLD: Playback + AF-ON + Down, then flick the power switch ON, keep USB plugged.")

    t0 = time.time(); seen = None
    while time.time() - t0 < a.wait:
        devs = usb_devs()
        if devs and set(devs) != seen:
            seen = set(devs)
            log("devices: %s" % ", ".join("0x%04X" % p for p in sorted(devs)))
            if PID_SERVICE in devs:
                log("SERVICE MODE DETECTED")
                break
            if PID_CONSOLE in devs:
                log("console already up (0x%04X) -> jump to stage E" % PID_CONSOLE)
                break
            if PID_WPD in devs and PID_SERVICE not in devs:
                log("only WPD (0x2382) present = normal mode. hold Playback+AF-ON+Down and re-plug.")
        time.sleep(1.5)
    else:
        log("no service-mode device within %ds. abort stage A." % a.wait)
        return 2

    devs = usb_devs()
    if PID_SERVICE in devs:
        txt = run([os.path.join("tools", "mlservice.py"), "probe"], timeout=180)
        m = re.findall(r"9340[^0-9A-Fa-f]+([0-9A-Fa-f]{4})", txt)
        log("word9340 seen: %s" % (m or "unknown",))
        if not a.no_enable and (not m or all(int(x, 16) == 0 for x in m)):
            log("word 9340 is 0 -> enabling console (RAM only)")
            run([os.path.join("tools", "mlservice.py"), "enable-console", "--confirm"], timeout=180)
            log("NOW: unplug the USB cable and plug it back in. camera stays powered by its battery/switch.")
            log("waiting for console CDC (0x%04X) ..." % PID_CONSOLE)
            t1 = time.time()
            while time.time() - t1 < 300:
                if PID_CONSOLE in usb_devs():
                    log("CONSOLE ENUMERATED")
                    break
                time.sleep(1.5)
            else:
                log("console did not appear in 300s")

    log("stage D: waiting for COM port")
    t2 = time.time(); port = None
    while time.time() - t2 < 180:
        cp = com_ports()
        if cp:
            log("COM: %s" % ", ".join("%s(%s)" % (d, n) for d, n in cp))
            port = cp[0][0]
            break
        time.sleep(1.5)
    if not port:
        log("no COM port; console bridge not up. abort.")
        return 3

    run([os.path.join("tools", "mlconsole.py"), "probe", "--port", port], timeout=120)

    log("stage F: read-only dq dump of Track F targets")
    dumpdir = os.path.join(ROOT, "tmp", "usb_dump_%s" % time.strftime("%H%M%S"))
    os.makedirs(dumpdir, exist_ok=True)
    for name, addr in TARGETS:
        txt = run([os.path.join("tools", "mlconsole.py"), "dq", addr, "--count", "2",
                   "--port", port], timeout=90)
        with open(os.path.join(dumpdir, "%s.txt" % name), "w", encoding="utf-8") as f:
            f.write(txt)
    log("dumps saved in %s" % dumpdir)
    log("=== stage 1 complete (read-only) ===")
    return 0


if __name__ == "__main__":
    sys.exit(main())

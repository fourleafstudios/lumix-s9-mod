# -*- coding: utf-8 -*-
"""mlphoto_pair.py - pairing watch + accctrl handshake + allmenu, all in foreground."""
import argparse, json, os, socket, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

def log(m):
    print("[%s] %s" % (time.strftime("%H:%M:%S"), m), flush=True)

def port_open(ip, port, t=0.35):
    s = socket.socket(); s.settimeout(t)
    try:
        s.connect((ip, port)); return True
    except Exception:
        return False
    finally:
        s.close()

def wait_port(ip, port, seconds):
    log("watching %s:%d for up to %ds (put camera on Remote Shooting & View)" % (ip, port, seconds))
    t0 = time.time(); n = 0
    while time.time() - t0 < seconds:
        n += 1
        if port_open(ip, port):
            log("PORT OPEN (probe #%d, %.1fs)" % (n, time.time() - t0))
            return True
        if n % 20 == 0:
            log("  still waiting... %ds" % int(time.time() - t0))
        time.sleep(0.5)
    log("timeout, port never opened")
    return False

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="192.168.54.1")
    ap.add_argument("--port", type=int, default=80)
    ap.add_argument("--wait", type=int, default=600)
    ap.add_argument("--now", action="store_true")
    ap.add_argument("--name", default="S9-PC")
    a = ap.parse_args()

    if not a.now and not wait_port(a.host, a.port, a.wait):
        return 2
    if a.now:
        log("skip wait, handshake now")

    import mlphoto_camcgi as C

    log("handshake (3 generations)...")
    ok = False; sid = None
    for i in range(1, 4):
        try:
            r = C.handshake(a.host, a.port, a.name)
            log("handshake -> %r" % (r,))
            sid = C.SESSION.get("id")
            if sid or (isinstance(r, dict) and r.get("result") == "ok"):
                ok = True; break
        except Exception as e:
            log("handshake error #%d: %r" % (i, e))
        time.sleep(1.5)

    if not ok:
        log("HANDSHAKE FAILED.")
        log("If the camera shows an approval box: press ALLOW / 许可. Do NOT pick manual input / PIN.")
        log("If it asks for a PIN or password, cancel it and return to the Remote Shooting & View main screen.")
        return 4

    log("handshake OK, session=%r" % (sid,))
    try:
        r = C.http_get(a.host, a.port, "mode=camcmd&value=recmode")
        log("recmode -> %r" % (r,))
    except Exception as e:
        log("recmode failed (may be harmless): %r" % (e,))

    log("fetching allmenu...")
    xml = None
    try:
        xml = C.http_get(a.host, a.port, "mode=getinfo&type=allmenu", timeout=15)
    except Exception as e:
        log("allmenu error: %r" % (e,))

    if isinstance(xml, dict):
        xml = json.dumps(xml, ensure_ascii=False)

    if xml:
        out = os.path.join(ROOT, "tmp", "allmenu_pair.xml")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "w", encoding="utf-8", errors="replace") as f:
            f.write(xml)
        log("allmenu saved %s (%d bytes)" % (out, len(xml)))
        keys = ["4K_PHOTO", "6K", "HLG", "PHOTO_FORMAT", "RAW_BIT", "HDR",
                "MULTI_EXPO", "LIVE_COMPOSITE", "BRACKET", "DRIVE_MODE", "PICTMODE"]
        up = xml.upper()
        for k in keys:
            v = up.count(k)
            log("  %-16s %s" % (k, ("HIT x%d" % v) if v else "-"))
    else:
        log("allmenu empty")

    try:
        cap = C.http_get(a.host, a.port, "mode=getinfo&type=capability", timeout=10)
        log("capability: %s" % (json.dumps(cap, ensure_ascii=False)[:500],))
    except Exception as e:
        log("capability failed: %r" % (e,))
    return 0

if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""mlphoto_wifi.py - Track F 本地 Wi-Fi 直连编排器 (纯本地/离线)

要求**手动输入要连接的设备**(SSID / IP), 不自动猜、不默认跳过。
连接相机 Wi-Fi 会掐断本机上网 -> 开干前记录原 Wi-Fi, 干完自动切回。

常用:
  wizard                         交互式手动输入设备并一键跑完(推荐)
  status                         看当前 Wi-Fi / 有线 / 相机端点
  capture                        记录当前 WLAN -> tmp/wifi_state.json
  restore                        切回记录的原 Wi-Fi(恢复上网)
  connect SSID --key K           连接指定相机 Wi-Fi(必填 SSID)
  wait --ip 192.168.54.1         等待指定相机端点
  preflight                      连通自检 + capability
  inject FEAT --ip 192.168.54.1  对指定设备跑一条注入配方
  run --ssid S --key K --ip IP --feat FEAT
                                 手动指定设备后一键: capture->connect->wait->preflight->inject->restore

配方: fourk_photo sixk_photo hlg_photo photo_format_raw bracket_hdr
      bracket_expo_multiexpo hrs_composite live_composite
"""
import argparse, json, os, re, socket, subprocess, sys, time, urllib.request, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, ".."))
TMP  = os.path.join(ROOT, "tmp")
STATE = os.path.join(TMP, "wifi_state.json")
CAM_IPS = ["192.168.54.1", "192.168.54.10", "192.168.0.1"]
PY = sys.executable or "python"

def log(m): print(m, flush=True)

def run(cmd, **kw):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", shell=isinstance(cmd, str), **kw)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except Exception as e:
        return -1, repr(e)

def ask(prompt, default=None, required=False):
    """手动输入; required=True 时空输入重问。非交互(stdin 非 tty)时用 default 或报错。"""
    while True:
        try:
            v = input(prompt).strip()
        except EOFError:
            if default is not None: return default
            raise SystemExit("[X] 需要交互输入, 但当前不是交互终端。请用参数显式指定。")
        if v: return v
        if default is not None: return default
        if not required: return ""
        log("  必须输入。")

def wlan_interfaces():
    rc, out = run(["netsh", "wlan", "show", "interfaces"])
    ifs, cur = [], {}
    for line in out.splitlines():
        s = line.strip()
        m = re.match(r"^SSID\s*:\s*(.+)$", s, re.I)
        if m and not re.match(r"^BSSID", s, re.I):
            cur["ssid"] = m.group(1).strip(); continue
        m = re.match(r"^(配置文件|Profile)\s*:\s*(.+)$", s, re.I)
        if m: cur["profile"] = m.group(2).strip(); continue
        m = re.match(r"^(状态|State)\s*:\s*(.+)$", s, re.I)
        if m: cur["state"] = m.group(2).strip(); continue
        m = re.match(r"^(名称|Name)\s*:\s*(.+)$", s, re.I)
        if m:
            if cur: ifs.append(cur)
            cur = {"name": m.group(2).strip()}
    if cur: ifs.append(cur)
    return ifs

def connected_wlan():
    for w in wlan_interfaces():
        if w.get("ssid"): return w
    return None

def wired_up():
    rc, out = run(["netsh", "interface", "show", "interface"])
    return any(re.search(r"(以太网|Ethernet)", l) and re.search(r"(已连接|Connected)", l) for l in out.splitlines())

def tcp_ok(ip, port=80, t=1.5):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM); s.settimeout(t)
    try: s.connect((ip, port)); return True
    except Exception: return False
    finally: s.close()

def http_getstate(ip, t=3.0):
    url = "http://%s/cam.cgi?%s" % (ip, urllib.parse.urlencode({"mode": "getstate"}))
    try:
        with urllib.request.urlopen(urllib.request.Request(url), timeout=t) as r:
            return True, r.read().decode("utf-8", "replace")[:120]
    except Exception as e:
        return False, repr(e)

def find_camera(ip=None):
    ips = [ip] if ip else CAM_IPS
    for x in ips:
        if tcp_ok(x):
            ok, body = http_getstate(x)
            if ok: return x, body
    return None, None

def cmd_status(_a):
    log("=" * 68); log("相机端点 / 网络状态"); log("=" * 68)
    w = connected_wlan()
    log("  Wi-Fi     : %s" % (("%s (profile=%s)" % (w.get("ssid"), w.get("profile"))) if w else "未连接"))
    log("  有线以太网: %s" % ("已连接(上网可保留)" if wired_up() else "未连接"))
    ip, body = find_camera()
    if ip: log("  相机端点  : %s  HTTP OK -> %r" % (ip, body))
    else:  log("  相机端点  : 未发现(需手动连相机 Wi-Fi)")
    return 0 if ip else 1

def cmd_capture(_a):
    os.makedirs(TMP, exist_ok=True)
    w = connected_wlan()
    st = {"ssid": w.get("ssid") if w else None, "profile": w.get("profile") if w else None,
          "saved_at": time.strftime("%Y-%m-%d %H:%M:%S")}
    json.dump(st, open(STATE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    log("[capture] 已记录原 Wi-Fi: %s (profile=%s)" % (st["ssid"], st["profile"]))
    return 0

def cmd_restore(_a):
    if not os.path.exists(STATE):
        log("[restore] 无记录, 跳过。请手动连回上网。"); return 1
    st = json.load(open(STATE, encoding="utf-8"))
    t = st.get("profile") or st.get("ssid")
    if not t: log("[restore] 记录为空, 跳过。"); return 1
    rc, out = run(["netsh", "wlan", "connect", "name=%s" % t])
    log("[restore] 切回 %s -> rc=%d" % (t, rc))
    return 0 if rc == 0 else 1

def _make_profile(ssid, key):
    import xml.sax.saxutils as sx
    e = lambda s: sx.escape(str(s))
    return ('<?xml version="1.0"?>\n'
            '<WLANProfile xmlns="http://www.microsoft.com/networking/WLAN/profile/v1">\n'
            ' <name>%s</name>\n <SSIDConfig><SSID><name>%s</name></SSID></SSIDConfig>\n'
            ' <connectionType>ESS</connectionType>\n <connectionMode>manual</connectionMode>\n'
            ' <MSM><security>\n'
            '  <authEncryption><authentication>WPA2PSK</authentication><encryption>AES</encryption><useOneX>false</useOneX></authEncryption>\n'
            '  <sharedKey><keyType>passPhrase</keyType><protected>false</protected><keyMaterial>%s</keyMaterial></sharedKey>\n'
            ' </security></MSM>\n</WLANProfile>\n') % (e(ssid), e(ssid), e(key))

def cmd_connect(a):
    ssid = a.ssid or ask("相机 Wi-Fi 名称(SSID, 必填): ", required=True)
    key = a.key
    if key is None:
        key = ask("相机 Wi-Fi 密码(可空): ", default="")
    rc, out = run(["netsh", "wlan", "connect", "name=%s" % ssid])
    if rc == 0 and "错误" not in out:
        log("[connect] 复用已存 profile 连接 %s 成功" % ssid); return 0
    if not key:
        log("[connect] 无已存 profile 且无密码, 请带 --key 或先在系统里手动连一次。"); return 1
    os.makedirs(TMP, exist_ok=True)
    pth = os.path.join(TMP, "cam_wlan_profile.xml")
    open(pth, "w", encoding="utf-8").write(_make_profile(ssid, key))
    rc2, _ = run(["netsh", "wlan", "add", "profile", "filename=%s" % pth, "user=current"])
    rc3, out3 = run(["netsh", "wlan", "connect", "name=%s" % ssid])
    log("[connect] 新建 profile rc=%d, 连接 rc=%d %s" % (rc2, rc3, out3.strip()[:100]))
    return 0 if rc3 == 0 else 1

def cmd_wait(a):
    ip = getattr(a, "ip", None)
    end = time.time() + a.timeout
    log("[wait] 轮询 %s (最多 %ds) ..." % (ip or "相机候选IP", a.timeout))
    while time.time() < end:
        hit, body = find_camera(ip)
        if hit: log("[wait] 命中 %s -> %r" % (hit, body)); return 0
        time.sleep(2)
    log("[wait] 超时。检查: 已连相机 Wi-Fi? IP 正确? 代理已关?"); return 1

def cmd_preflight(_a):
    rc, out = run([PY, "-X", "utf8", os.path.join(HERE, "mlphoto_preflight.py")])
    print(out); return rc

def cmd_inject(a):
    ip = getattr(a, "ip", None)
    hit, _ = find_camera(ip)
    host = hit or ip or "192.168.54.1"
    log("[inject] 设备=%s 配方=%s" % (host, a.feature))
    rc, out = run([PY, "-X", "utf8", os.path.join(HERE, "mlphoto_inject.py"),
                   "recipe", a.feature, "--host", host])
    print(out); return rc

def _do_run(ssid, key, ip, feat, timeout, no_restore):
    os.makedirs(TMP, exist_ok=True)
    rc_all = 0
    try:
        cmd_capture(None)
        cmd_connect(argparse.Namespace(ssid=ssid, key=key))
        if cmd_wait(argparse.Namespace(ip=ip, timeout=timeout)) != 0:
            rc_all = 1; raise SystemExit
        if cmd_preflight(None) != 0:
            log("[run] preflight 未通过, 停止注入。"); rc_all = 1; raise SystemExit
        if feat:
            if cmd_inject(argparse.Namespace(feature=feat, ip=ip)) != 0: rc_all = 1
        else:
            log("[run] 未指定配方, 只做连通自检。")
    except SystemExit:
        pass
    finally:
        if not no_restore:
            log("\n[run] 收尾: 切回原 Wi-Fi 恢复上网")
            cmd_restore(None)
    return rc_all

def cmd_run(a):
    ssid = a.ssid or ask("相机 Wi-Fi 名称(SSID, 必填): ", required=True)
    key = a.key if a.key is not None else ask("相机 Wi-Fi 密码(可空): ", default="")
    ip = a.ip or ask("相机 IP(默认 192.168.54.1): ", default="192.168.54.1")
    return _do_run(ssid, key, ip, a.feat, a.timeout, a.no_restore)

def cmd_wizard(_a):
    log("=" * 68); log("手动输入要连接的设备"); log("=" * 68)
    ssid = ask("  相机 Wi-Fi 名称(SSID, 必填): ", required=True)
    key  = ask("  相机 Wi-Fi 密码(可空): ", default="")
    ip   = ask("  相机 IP(默认 192.168.54.1): ", default="192.168.54.1")
    feat = ask("  注入配方(默认 hrs_composite; 只自检填 none): ", default="hrs_composite")
    feat = None if feat.lower() == "none" else feat
    return _do_run(ssid, key, ip, feat, 90, False)

def main():
    ap = argparse.ArgumentParser(description="DC-S9 TrackF 本地 Wi-Fi 直连编排器(手动指定设备)")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("wizard")
    sub.add_parser("status")
    sub.add_parser("capture")
    sub.add_parser("restore")
    p = sub.add_parser("connect"); p.add_argument("ssid", nargs="?"); p.add_argument("--key", default=None)
    p = sub.add_parser("wait"); p.add_argument("--ip", default=None); p.add_argument("--timeout", type=int, default=90)
    sub.add_parser("preflight")
    p = sub.add_parser("inject"); p.add_argument("feature"); p.add_argument("--ip", default=None)
    p = sub.add_parser("run")
    p.add_argument("--ssid", default=None); p.add_argument("--key", default=None)
    p.add_argument("--ip", default=None); p.add_argument("--feat", default=None)
    p.add_argument("--timeout", type=int, default=90); p.add_argument("--no-restore", action="store_true")
    a = ap.parse_args()
    t = {"wizard": cmd_wizard, "status": cmd_status, "capture": cmd_capture, "restore": cmd_restore,
         "connect": cmd_connect, "wait": cmd_wait, "preflight": cmd_preflight,
         "inject": cmd_inject, "run": cmd_run}
    if not a.cmd: ap.print_help(); return 2
    return t[a.cmd](a)

if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""mlpsm_probe.py — DC-S9 psm HTTP 端点探针 / 抓包器（Track F · T2 通道）

psm 在相机 USB 网络(NCM/RNDIS)上跑一个 HTTP 服务，默认相机侧 192.168.54.1
（亦见 192.168.0.1 / 192.168.0.10）。已从 rootfs/usr/pvc/bin/psm 字符串确认端点：
    GET  /remote/get-state        -> <camrply>...<lc_state><lc_shoot_num>...<hrs_num>...
    GET  /remote/get-setting      -> 当前设置
    GET  /remote/get-lvport /get-lvport
    POST /flow/xml/start          -> PsmCmd_JsonXmlStart_Reply
    POST /flow/xml/control        -> 改菜单 enable/value（NET_DATA_SETTING_TYPE_* 注入）
    POST /flow/xml/send           -> 通用发送
    GET  /flow/record/info /flow/sdCard/status /flow/device/number
    POST /remote/camcmd /remote/camctrl /remote/set-setting
Content-Type: text/xml, application/json。

用法（不联网也能 --help / 离线检查）:
    python -X utf8 tools/mlpsm_probe.py --help
    python -X utf8 tools/mlpsm_probe.py state  --base http://192.168.54.1
    python -X utf8 tools/mlpsm_probe.py get /remote/get-setting
    python -X utf8 tools/mlpsm_probe.py xmlstart
    python -X utf8 tools/mlpsm_probe.py xmlcontrol --xml-file payload.xml
    python -X utf8 tools/mlpsm_probe.py xmlsend   --xml-file payload.xml
    python -X utf8 tools/mlpsm_probe.py probe            # 逐个 GET 探活并记录
所有请求/响应原样写入 capture 日志（jsonl），供"一起抓包"复盘与 schema 标定。
"""
import argparse, json, os, sys, time, urllib.request, urllib.error

CAP_LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tmp", "psm_capture.jsonl")

def _record(rec):
    os.makedirs(os.path.dirname(CAP_LOG), exist_ok=True)
    rec["ts"] = time.strftime("%Y-%m-%d %H:%M:%S")
    with open(CAP_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")

def req(base, path, method="GET", data=None, ctype="text/xml", timeout=6.0):
    url = base.rstrip("/") + path
    hdrs = {"User-Agent": "mlpsm/0.1", "Accept": "*/*"}
    body = None
    if data is not None:
        body = data.encode("utf-8") if isinstance(data, str) else data
        hdrs["Content-Type"] = ctype
    r = urllib.request.Request(url, data=body, headers=hdrs, method=method)
    t0 = time.time()
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            rb = resp.read(); status = resp.status; rh = dict(resp.headers)
    except urllib.error.HTTPError as e:
        rb = e.read(); status = e.code; rh = dict(e.headers)
    except Exception as e:
        _record({"kind": "error", "url": url, "method": method, "err": f"{type(e).__name__}: {e}"})
        print(f"[ERR] {method} {url} -> {type(e).__name__}: {e}")
        return None, str(e)
    txt = rb.decode("utf-8", "replace")
    _record({"kind": "http", "url": url, "method": method, "status": status,
             "req_body": (body.decode("utf-8","replace") if body else None),
             "resp_headers": rh, "resp_body": txt[:8000]})
    print(f"[{status}] {method} {url}  ({len(rb)}B, {int((time.time()-t0)*1000)}ms)")
    print(txt[:1500])
    return status, txt

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://192.168.54.1", help="相机 psm 基址")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("state"); sub.add_parser("setting"); sub.add_parser("probe")
    sub.add_parser("xmlstart")
    g = sub.add_parser("get"); g.add_argument("path", nargs="?", default="/remote/get-state")
    for name in ("xmlcontrol", "xmlsend"):
        p = sub.add_parser(name); p.add_argument("--xml-file", required=True)
    a = ap.parse_args()
    if a.cmd == "state":   return req(a.base, "/remote/get-state")
    if a.cmd == "setting": return req(a.base, "/remote/get-setting")
    if a.cmd == "get":     return req(a.base, a.path)
    if a.cmd == "xmlstart":return req(a.base, "/flow/xml/start", "POST", "<xml/>")
    if a.cmd in ("xmlcontrol", "xmlsend"):
        with open(a.xml_file, "r", encoding="utf-8") as f: payload = f.read()
        path = "/flow/xml/control" if a.cmd == "xmlcontrol" else "/flow/xml/send"
        return req(a.base, path, "POST", payload)
    if a.cmd == "probe":
        for p in ["/remote/get-state","/remote/get-setting","/flow/record/info",
                  "/flow/sdCard/status","/flow/device/number"]:
            req(a.base, p)

if __name__ == "__main__":
    main()

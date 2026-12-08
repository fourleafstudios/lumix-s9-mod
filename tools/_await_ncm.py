# -*- coding: utf-8 -*-
# 等待 NC M 网卡出现, 出现即自动跑 preflight(capability 抓取) + 基线备份, 一次到位
import subprocess, socket, os, sys, time, json, re, urllib.request, urllib.parse
ROOT="D:/DSH/work/lumix-s9-mod"
TMP=os.path.join(ROOT,"tmp"); os.makedirs(TMP,exist_ok=True)
CAND=["192.168.54.1","192.168.54.10","192.168.0.1"]
TYPES=["NET_DATA_SETTING_TYPE_4K_PHOTO","NET_DATA_SETTING_TYPE_4K_PHOTO_ASPECT","NET_DATA_SETTING_TYPE_6K4K_PHOTO",
       "NET_DATA_SETTING_TYPE_HLG_PHOTO","NET_DATA_SETTING_TYPE_PHOTO_FORMAT","NET_DATA_SETTING_TYPE_RAW_BIT",
       "NET_DATA_SETTING_TYPE_DRIVE_MODE","NET_DATA_SETTING_TYPE_BRACKET_HDR","NET_DATA_SETTING_TYPE_HRS_QUALITY"]
def http(host,path,params,timeout=4.0):
    url="http://%s%s?%s"%(host,path,urllib.parse.urlencode(params)) if params else "http://%s%s"%(host,path)
    try:
        with urllib.request.urlopen(urllib.request.Request(url),timeout=timeout) as r:
            return True,r.status,r.read().decode("utf-8","replace")
    except Exception as e:
        return False,None,repr(e)
def find_host(deadline=150):
    t0=time.time()
    while time.time()-t0<deadline:
        for ip in CAND:
            try:
                s=socket.socket(); s.settimeout(1.2); s.connect((ip,80))
                s.sendall(b"GET /cam.cgi?mode=getstate HTTP/1.0\r\n\r\n")
                d=s.recv(256); s.close()
                if d.strip(): return ip,d
            except Exception: pass
        time.sleep(2)
    return None,None
print("等待相机 NCM HTTP 端点 (最长150s) ...")
ip,state=find_host()
if not ip:
    print("超时: 相机端点未出现。请确认 FlClash 已关 + 相机已切 NCM 插线。"); sys.exit(2)
print("发现端点 %s, getstate=%r" % (ip, state[:100]))
ok,st,body=http(ip,"/cam.cgi",{"mode":"getinfo","type":"capability"},6.0)
print("capability: ok=%s status=%s len=%d" % (ok,st,len(body or "")))
if ok:
    open(os.path.join(TMP,"capability_last.xml"),"w",encoding="utf-8").write(body)
    print("已存 tmp/capability_last.xml")
    print("\n-- 目标 TYPE 值域(解析) --")
    found={}
    for t in TYPES:
        m=re.search(t+r".{0,240}", body)
        if m:
            vals=[a or b for a,b in re.findall(r"<value>([^<]+)</value>|value[\"'\s:=]+([A-Za-z0-9_:+\-\.]+)", m.group(0))]
            found[t]=vals
            print("  %-40s %s"%(t.replace("NET_DATA_SETTING_TYPE_",""), ", ".join(vals) if vals else "(见原始XML)"))
    miss=[t for t in TYPES if t not in found]
    if miss: print("  capability 未列: %s" % ", ".join(x.replace("NET_DATA_SETTING_TYPE_","") for x in miss))
    # 基线: 读不到就记 UNVERIFIED(以 capability 为事实源)
    base={}
    for t in TYPES:
        rok,_,rb=http(ip,"/cam.cgi",{"mode":"getsetting","type":t},3.0)
        m=re.search(r"<value>\s*([^<]*?)\s*</value>", rb or "")
        base[t]={"readback": m.group(1) if m else None, "getsetting_http_ok": rok,
                 "capability_values": found.get(t)}
    json.dump({"host":ip,"ts":time.strftime("%F %T"),"types":base},open(os.path.join(TMP,"baseline.json"),"w",encoding="utf-8"),ensure_ascii=False,indent=1)
    print("\n基线已存 tmp/baseline.json")
    print("\n=== GO === 现在可执行: python tools/mlphoto_inject.py probe hrs_composite --dry-run --host %s" % ip)
else:
    print("capability 失败:", body[:160]); sys.exit(3)

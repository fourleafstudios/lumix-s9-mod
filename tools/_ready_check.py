# -*- coding: utf-8 -*-
# 开始前环境就绪检查: 网卡/路由/TUN/COM/分区镜像/注入工具, 全部只读
import subprocess, socket, os, sys, time
ROOT="D:/DSH/work/lumix-s9-mod"
def sh(cmd):
    r=subprocess.run(cmd,shell=True,capture_output=True,text=True,encoding="utf-8",errors="replace")
    return r.stdout
ok=lambda b:"PASS" if b else "WAIT"
print("="*70); print("TrackF 开始前就绪检查"); print("="*70)

# 1) NCM 网卡(54段)
out=sh("powershell -NoProfile -Command \"Get-NetIPAddress -AddressFamily IPv4 | Select-Object IPAddress,InterfaceAlias | Format-Table -AutoSize\"")
ncm=[l for l in out.splitlines() if "192.168.54" in l]
print("[1] NCM 网卡(192.168.54.x): %s -> %s" % (ncm or "未出现", ok(bool(ncm))))

# 2) TUN 状态
ps=sh("tasklist")
tun=[l for l in ps.splitlines() if "FlClash" in l or "mihomo" in l]
print("[2] FlClash/TUN 进程: %s -> %s (运行中会假连通, 需关或加直连)" % (len(tun), "WAIT" if tun else "PASS"))

# 3) 相机 HTTP 端点
host=None
for ip in ["192.168.54.1","192.168.54.10","192.168.0.1"]:
    s=socket.socket(); s.settimeout(1.5)
    try:
        s.connect((ip,80))
        s.sendall(b"GET /cam.cgi?mode=getstate HTTP/1.0\r\n\r\n")
        d=s.recv(256); s.close()
        if b"HTTP" in d or d.strip():
            host=ip; print("[3] 相机端点 %s getstate 回包 %dB -> PASS" % (ip,len(d))); break
    except Exception:
        pass
if not host: print("[3] 相机 HTTP 端点: 未就绪 -> WAIT (切 NCM 后重跑)")

# 4) 分区镜像(离线基准仍在)
p5="D:/DSH/work/magiclumix/20_固件数据_FIRMWARE/分区05_主程序_program.bin"
p6="D:/DSH/work/magiclumix/20_固件数据_FIRMWARE/分区06_压缩主程序LZ4解压_compress_pr_unpacked.bin"
print("[4] 静态镜像 P05/P06 在位: %s/%s -> %s" % (os.path.exists(p5), os.path.exists(p6), ok(os.path.exists(p5) and os.path.exists(p6))))

# 5) 注入工具自检(离线 mock)
import subprocess
r=subprocess.run([sys.executable,"-X","utf8",os.path.join(ROOT,"tools/mlphoto_inject.py"),"selftest"],capture_output=True,text=True,encoding="utf-8",errors="replace")
tail=[l for l in r.stdout.splitlines() if "PASS" in l or "汇总" in l]
print("[5] 注入工具离线自检: %s" % (tail[-1] if tail else r.stdout[-120:]))

# 6) capability 缓存
cap=os.path.join(ROOT,"tmp/capability_last.xml")
print("[6] capability 缓存: %s -> %s" % ("有" if os.path.exists(cap) else "无(首连后生成)", ok(os.path.exists(cap))))

# 7) baseline 文件
base=os.path.join(ROOT,"tmp/baseline.json")
print("[7] 基线文件 baseline.json: %s -> %s" % ("有" if os.path.exists(base) else "无(第3步生成)", ok(os.path.exists(base))))

print("\n判定: ", "GO (可开始第2步自检)" if host else "WAIT (先完成第0/1步: 关FlClash + 相机切NCM插线)")

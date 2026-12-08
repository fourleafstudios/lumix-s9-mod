# -*- coding: utf-8 -*-
# 补一个 B5 的主动免疫: 检查 192.168.54.0/24 路由走向 + FlClash TUN 网卡占用
import subprocess, re, sys
def sh(cmd):
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.stdout
print("== 网卡(关注 192.168.54.x 与 Meta/TUN) ==")
out = sh("powershell -NoProfile -Command \"Get-NetIPAddress -AddressFamily IPv4 | Where-Object {$_.IPAddress -like '192.168.*' -or $_.IPAddress -like '10.*'} | Select-Object IPAddress,InterfaceAlias | Format-Table -AutoSize\"")
print(out[:1500])
print("== 路由表 192.168.54 路径 ==")
rt = sh("route print -4")
for line in rt.splitlines():
    if "192.168.54" in line or "192.168.0" in line:
        print("  " + line.strip())
print("== TUN/Clash 进程 ==")
ps = sh("tasklist")
for name in ["Clash","Meta","mihomo","FlClash","verge"]:
    hits=[l for l in ps.splitlines() if name.lower() in l.lower()]
    for h in hits[:3]: print("  " + h.strip())
if not any("Clash" in ps or "mihomo" in ps or "Meta" in ps for _ in [1]):
    pass
print("(空=未发现 Clash 系进程)")

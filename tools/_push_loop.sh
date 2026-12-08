#!/bin/bash
cd /d/DSH/work/lumix-s9-mod || exit 1
for i in $(seq 1 40); do
  if git push origin HEAD 2>/dev/null | grep -q master; then echo "[$(date +%H:%M:%S)] PUSHED via 22 try$i"; exit 0; fi
  if git push ssh://git@ssh.github.com:443/wlxz-v/lumix-s9-mod.git HEAD 2>/dev/null | grep -q master; then echo "[$(date +%H:%M:%S)] PUSHED via 443 try$i"; exit 0; fi
  echo "[$(date +%H:%M:%S)] fail $i"
  sleep 40
done
echo GIVEUP
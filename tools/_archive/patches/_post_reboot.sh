#!/bin/bash
cd /d/DSH/work/lumix-s9-mod || exit 1
export P06_PATH=D:/DSH/work/magiclumix/20_固件数据_FIRMWARE/分区06_压缩主程序LZ4解压_compress_pr_unpacked.bin
export P09_PATH=D:/DSH/work/magiclumix/20_固件数据_FIRMWARE/分区09_启动后3副本_postboot3_r.bin
export PYTHONIOENCODING=utf-8
python -X utf8 tools/_log_ntsc3k.py
echo "=== ports ==="
python -X utf8 tools/_ports.py
echo "=== scan ==="
for i in 1 2 3 4 5 6; do
  out=$(python -X utf8 tools/s9stock.py scan --port COM3 2>&1 | tail -3)
  echo "$out"
  echo "$out" | grep -q "CLEAN\|drift" && break
  sleep 8
done
echo DONE

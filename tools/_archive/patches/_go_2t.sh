#!/bin/bash
cd /d/DSH/work/lumix-s9-mod || exit 1
export P06_PATH=D:/DSH/work/magiclumix/20_固件数据_FIRMWARE/分区06_压缩主程序LZ4解压_compress_pr_unpacked.bin
export P09_PATH=D:/DSH/work/magiclumix/20_固件数据_FIRMWARE/分区09_启动后3副本_postboot3_r.bin
export PYTHONIOENCODING=utf-8
echo "=== restore 3k169_120p_stock ==="
python -X utf8 experimental_hfr_120p_untested/tools/mlmode_s9_hfr_exp.py restore 3k169_120p_stock --port COM3 2>&1 | tail -3
echo "=== install 3k169_120p_2t ==="
python -X utf8 experimental_hfr_120p_untested/tools/mlmode_s9_hfr_exp.py install 3k169_120p_2t --no-lv --port COM3 2>&1 | tail -6
echo "=== status ==="
python -X utf8 experimental_hfr_120p_untested/tools/mlmode_s9_hfr_exp.py status 3k169_120p_2t --port COM3 2>&1 | tail -2
echo DONE

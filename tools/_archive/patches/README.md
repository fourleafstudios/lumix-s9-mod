# `tools/_archive/patches/` — 归档的开发期脚本（禁止重跑）

这个目录里的 33 个脚本全部是 2026-12-08 一次性修复/探针期间用过的临时脚本。
**它们的作用已经落地到正式工具里，不要再执行。** 每个文件头都带 `[已归档 · 禁止重跑]` 横幅。

## 为什么归档而不是删除

保留是为了考古：真机数据回来之后如果某档行为可疑，能查到"当时是用哪段探针读出来的"。
但留在 `tools/` 根目录会误导人——看上去像常规工具，随手一跑就会在已修文件上做二次 patch。

## 分组

| 前缀 | 个数 | 当时用途 | 现在的正式归属 |
|---|---|---|---|
| `_gen_422_tables*` / `_422_tables_gen.py` | 4 | 生成 4:2:2 十档 qwords 表 | `tools/mls9txt.py --x422` / `tools/mlmode_s9_422_exp.py` |
| `_probe_chk*` / `_probe_fhd120*` | 4 | FHD 120p 窗口/时序探针 | `tools/hfr120_exp_suite.py verify` |
| `_probe_rec*` / `_probe_ref*` | 8 | 记录/参考帧字段读取探针 | `tools/hfr120_exp_suite.py` 的 `verify_one` 不变量 |
| `_probe_run*` / `_probe_seg*` | 9 | 分段写入崩溃定位 | `tools/mlmode_s9_422_exp.py` 的抽检读回 |
| `_recover_422*` | 8 | 422 写入失败后的回滚尝试 | `install/restore` + `--no-lv` 默认关闭 LV 热写 |

## 如果真机现场需要重做一次探针

不要在归档里改脚本。做法是从正式工具里调：

```bash
# 单档编译期校验（不碰 USB）
python -X utf8 tools/hfr120_exp_suite.py verify

# 真机 dry-run（打印将发送的 shell 命令，不写设备）
python -X utf8 tools/mlmode_s9_422_exp.py install x422_3k_cs_120p --dry-run --no-lv

# 读回抽检（写后每 16 条抽 1 + 全部 scratch）
python -X utf8 tools/mlmode_s9_422_exp.py restore x422_3k_cs_120p --no-lv --port COM3
```

需要新的探针就用新文件名放 `tools/`（不带 `_` 前缀，或者放 `wip/`），别复活这里面的脚本。

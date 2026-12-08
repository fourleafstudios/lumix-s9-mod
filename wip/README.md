# wip/ —— 未合并的进行中工作

这个目录放**不属于当前稳定路径**、但不想丢的东西。里面的文件不参与构建，
不被任何工具导入，只是留档。

## `mls9txt_422_wip.py`

`tools/mls9txt.py` 的一个变体，多出 4:2:2 探索档支持：

- `mode_qwords_422(mode_key)` —— 从 `mlmode_s9_422_exp.EXPERIMENTAL_MODES` 取档位
- `build_mode_422(mode_key)` —— 生成 `EXP422-<KEY>-BEGIN/END` 包
- `build --x422` —— 一次性生成全部 422 档位
- `S9AUTO_X422.TXT` 分组自动脚本（422 档位互斥几何，不能和普通档合并）

**为什么单独放这里**：这部分依赖 `tools/mlmode_s9_422_exp.py` 和
`tools/mlmode_s9.py` 的另一批未提交改动，而那两个文件目前是别人在做的工作区
改动。把它们混进稳定路径的提交，会让「web 端和批处理都走原始注入激活」这件事
无法单独回滚。

**怎么合并回去**：等 422 探索档本身定稿后，把这里的 5 处差异手工搬回
`tools/mls9txt.py`：`mode_qwords_422` / `build_mode_422` / `cmd_list` 的
x422 打印 / `--x422` 参数 / `cmd_build` 的 422 分支 + autostart 分组。

注意 `tools/mls9txt.py` 当前的 `PRESETS["daily"]` 顺序是
`S9_0B → S9_NR0 → S9_MENU`（`S9_MENU` 必须最后，因为它切菜单指针），
这个顺序**在合并时不要退回去**。

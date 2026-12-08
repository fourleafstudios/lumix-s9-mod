# SD 卡激活路径（已归档）

**状态：归档，不再作为任何默认路径。** 目录内容保留可运行，但 web 端和批处理
都已经不再调用它。归档原因只有一条：**不稳定**。

## 为什么归档

这条路径依赖相机自己的行导向 script 解释器，链路有四段，每段都可能是失败点：

1. 脚本文件先经 XMODEM 落到 SD 卡根目录 `A:\`
2. 再由人（或批处理）触发一次 `script A:\NNNN.TXT`
3. 相机 shell 后台逐行执行，`script` 立刻返回，真实写入在后台继续
4. 必须静置几十秒才能核对，且中途掉一行不会有任何提示

实测出现的失败形态：卡类型/批次差异导致 XMODEM 静默丢块；某些卡上
`script` 读到 EOF 前就返回，剩下的行丢失；`S9MSG-END` 不回显；某条地址让
shell 线程崩掉后整段后续指令全部作废。多用户反馈「明明跑了但没生效」，
就是这一段。**"不报错但也没写进去"** 比直接报错更贵。

`tools/mls9c1.py` 是更早的二进制容器尝试，docstring 里已写明被真机证伪
（相机把 1236 字节 ARM64 blob 按行拆开逐条当命令喂给命令表），一并归档。

## 现在用什么

| 用途 | 工具 |
| --- | --- |
| web 端注入 | `https://wlxz-v.github.io/lumix-s9-mod/` 第 2/3 步（WebSerial 直连） |
| 批处理注入 | `S9_INJECT.bat` → `tools/s9direct.py` |
| 单条手工排查 | `tools/mlprores.py` / `tools/mlunlock_s9.py` 的 status/mode |
| 生成 TXT 载荷（仅供归档路径用） | `tools/mls9txt.py build ...`，输出到本目录 |

三条稳定路径共用 `tools/mls9txt.py` 的同一套构建器（`build_s0b` /
`build_menu` / `build_s1` / `build_mode`），所以补丁字永远只有一份来源，
不会出现「web 修了、批处理没修」的漂移。

## 本目录内容

| 路径 | 是什么 |
| --- | --- |
| `S9_LOADER.bat` | 旧的 SD 路径批处理菜单。**需要相机侧手动触发脚本**，保留仅供参考 |
| `mls9c1.py` | 最早的二进制容器尝试，已被真机证伪 |
| `mlmode_verify.py` | 逐档回归：XMODEM 推档位 TXT → 触发 → 静置 → 回读比对 |
| `dist_txt_card/` | `mls9txt.py build` 的输出目录（`S9_*.TXT` / `S9AUTO.TXT`） |
| `dist_sd_card/` | 早期 SD 卡目录布局的产物 |
| `dist_menu_unlock/` | 早期菜单解锁的 SD 载荷 |
| `docs/06_SD卡载荷使用手册.md` | 旧手册。**其中的操作步骤已不推荐**，但底层的 shell 命令语义（`eq`/`ed`/`ew`/`dq`、`A:\` 前缀、151ms/条）仍然准确，查命令格式可以看 |

## 如果确实要用归档路径

它没有被删掉，能跑。前提是你接受「不报错也可能没写进去」：

```
python -X utf8 archive\sd_activation\mlmode_verify.py --all --dry-run
```

真要跑就先 `--dry-run` 看计划，再逐档单推（`dist_txt_card/S9_<MODE>.TXT` 一个一个来），
跑完必须逐 qword 回读比对 —— 不要相信 `script` 返回提示符就等于写完了。

## 恢复回主线

归档路径做的任何写入都是纯 RAM，断电即复原。要回到原厂状态用稳定路径的还原：

```
python -X utf8 tools\s9direct.py restore --feature all
```

## 目录内脚本的路径依赖

`S9_LOADER.bat` 与 `mlmode_verify.py` 原本从仓库根目录运行，现在位置变了。
它们的启动命令里比较稳的写法是先回根再加 `tools` 到 `sys.path`：

```bat
cd /d "%~dp0\..\.."
python -X utf8 archive\sd_activation\mlmode_verify.py --all
```

`mlmode_verify.py` 里的 `from xmodem import XMODEM` 和 `mlmode_verify.py:53`
的 `os.path.join(mls9txt.outdir(), name)` 都还能工作，因为
`tools/mls9txt.py` 的 `outdir()` 已经指向本目录的 `dist_txt_card/`。

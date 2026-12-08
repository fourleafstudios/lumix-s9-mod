# dist_web · 纯前端激活器

两个文件，零依赖，可离线：

- `index.html` —— 页面本体（HTML + 内联 CSS/JS）
- `payload.js` —— schema 10 载荷，1693 条写操作，deflate-raw + base64

## 怎么打开

**必须走 http(s) 或 localhost，不能 file://** —— 浏览器在 `file://` 下禁用 WebUSB / WebSerial。

| 平台 | 命令 |
| --- | --- |
| Windows | 双击上级目录的 `启动网页激活器.bat` |
| macOS | `bash 启动网页激活器.command`（或 `chmod +x` 后双击） |
| Linux | `bash 启动网页激活器-linux.sh` |
| 安卓 | Termux 里 `sh 启动网页激活器.sh`，Chrome 开 `http://127.0.0.1:8731/` |
| 任意 | 把本目录整个传到任何 HTTPS 静态托管，直接访问 `index.html` |

手动等价命令：`python3 -m http.server 8731 --bind 127.0.0.1`（在本目录内执行）。

## 浏览器要求

Chromium 内核：Chrome / Edge / 安卓 Chrome / ChromeOS。Firefox、Safari、任何 iOS 浏览器都不行（没有 WebUSB/WebSerial）。

安卓 Chrome 没有 WebSerial，页面会自动退到 USB CDC-ACM（WebUSB）通路，功能相同。

## 不要改的常量

`payload.js` 由 `tools/webgen/_emit_payload.py` 生成，里面每个地址与补丁字都来自 `mlprores.py` / `mls9txt.py` 并在构建期逐字节比对过。要改就改 python 再重跑生成器，别手改这个文件。

> 模式总数：15（含 `X422_4K_OG_50p` · 4K Open Gate 变形宽银幕 H.264 10-bit 4:2:2 / 3840×2160@50p，2026-12-09 真机 PASS）。

## 多档一并导入（一个帧率一档）

- 第 3 步新增勾选式多选区，按**原厂档位**分组：同组内的一档只能选一个，否则共用同一菜单槽、后下发的覆盖前面的。
- 勾选多档后先做**地址级冲突分析**：显示 原始条数 → 合并后条数、去重条数、预计耗时，并列出「同址不同值」的地址与覆盖链（前 5 条）。
- 零冲突时提示「可以同时驻留」；有冲突或同槽占用时按钮改为二次确认（再点一次才下发，明示后者覆盖前者）。
- `导出合并 .TXT` 生成 `S9_MULTI_<N>MODE.TXT`，内容为 `eq <va9> <qword>`，可直接走 S9_INJECT 或串口手工核对。
- 离线等价命令：`python -X utf8 tools/mls9txt.py build --merge 3kog_100p,cs6k_25p` → 打印「原始→合并/去重」与同址冲突前 5 条，产出 `archive/sd_activation/dist_txt_card/S9_MERGE_<N>MODE_<hash>.TXT`（与网页导出同一套合并语义）。
- 已知零冲突组合示例：`cs6k_25p + 3kog_100p`；完全等价别名：`3kog_100p + 3kog_100p_exp`（78 条全同值）。
- 注意：100p 与 120p 系列共用时序行 `0x11E3F5B70` 与 scratch `0x11E5B6380`，不要同时勾选；切换前先 restore 或扣电池。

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

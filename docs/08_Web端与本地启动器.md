# 08 Web 端与本地启动器（网页激活器）

> 目标硬件：LUMIX DC-S9（`DSCD641`，固件 0210）。页面全部逻辑在浏览器里跑，不联网、不上传任何数据；所有地址与补丁字来自 `mlprores.py` / `mls9txt.py`，构建期逐字节校验过。

## 一 文件构成

| 文件 | 作用 |
| --- | --- |
| `启动网页激活器.bat` | Windows 一键启动器：探测 Python → 起 `127.0.0.1:8731` 本地服务 → 轮询端口就绪 → 用 Chrome/Edge 开页面 → 关窗即停服务 |
| `dist_web/index.html` | 单页应用本体（HTML + 内联 CSS/JS，无任何外部依赖） |
| `dist_web/payload.js` | schema 10 载荷：1693 条写操作，deflate-raw + base64（9.3 KB） |
| `tools/webgen/_emit_payload.py` | 载荷生成器：从 python 参考实现导出 JSON 并逐模块比对 |

`index.html` 里没有任何 CDN 引用，拷到 U 盘也能开。**但从 `file://` 打开时浏览器禁止 WebUSB/WebSerial**，必须走 `http://127.0.0.1` 或 `https://`。这就是要那个 bat 的原因。

## 二 页面四步

### 第 1 步 WebUSB 开串口（一次性，每次开机都要做）

1. 相机关机。按住 **回放键 + AF-ON + 下方向键**，再拨电源开关，进服务模式。
2. USB-C 连电脑，设备管理器应出现 `04DA:2370`（不是 `04DA:FFFE`）。
   如果已经显示 `04DA:FFFE`，说明相机**已经在串口模式**了——这时点「连接并只读校验」会识别到设备并提示「已在 CDC 串口模式，直接去第 2 步」，不再报「找不到兼容设备」。
3. 页面点「连接并只读校验」→ 弹窗里选那个 `04DA:2370`。
4. 点「写入 RAM 9340=1」，成功后面板显示 `RAM 实时 9340 = 1`。
5. **拔掉 USB 线再插回**，Windows 才会枚举出 `COM3`（CDC-ACM）。

页面在这一步做的事和 `mlservice.py enable-console --confirm` 完全一致：先读 `CBW 0xA3` 确认机型是 `DSCD641`，再确认存档 9340（0x10 / 0x11 两份）都是 0，写之前只允许 live 为 0，写完回读逐字节校验，最后确认两份存档一个字节都没动。

### 第 2 步 WebSerial 注入 ProRes

串口 115200-8N1。点「获取串口」选 COM3，然后：

- **一键安装并校验**：按 python 侧固定写序下发 53 条 —— 派发器代码 `0x11E5AA400`（1264 B）→ hook `0x11C774A20` → CTL 控制块 `0x11E5AA580..5A0`（整块 32 B）→ 4K 门槛 `0x11F0ED7F8`。每条写完立刻回读比对该 qword。
- **仅切换当前策略**：只改 CTL 的 `level`（1=422 / 2=422 HQ），不重写代码。
- **读取实时状态**：回读 hook、CTL、4K 门槛三处，判断当前是原厂还是已注入。
- **双向无损卸载**：hook 恢复原指令 `0x97FFE7BBF900041F`、CTL 整块清零、4K 门槛恢复 `0x1A80002152A81801`。

勾选框「接管 4K Bank-7 门槛」默认开，`res_mask = 0x00001880`（FHD + UHD4K + C4K）；取消勾选则 mask 退成 `0x00001000`（只 FHD）。

装完**必须拔掉 USB 线**——串口连着时相机锁在 PC 连接态，菜单只读，看不到改动。拔线后进入「录制文件格式」应当**直接看到 ProRes 422 / 422 HQ**（42 档），MOV 质量列表底部**直接出现 200–800M All-Intra**（43 档）。若没看到，再把「录制文件格式」切一次（PAL↔NTSC 或换一次再换回来）强制刷新菜单缓存即可——切换是没看到时的补救，不是必做。

### 第 3 步 原生菜单与 14 档

- **日常包**：`S9_0B`（All-I 43 行扩表）+ `S9_MENU`（142 行 → 185 行菜单表重建 + 两处指针改指 scratch）+ `S9_NR0`（28 站点把降噪/锐化归零），共 316 条写入。
- **单模式**：从 14 档里选一个下发，条数 27–147 不等。

14 档全部与 python `mlmode_s9._compile_qwords()` 逐字节一致（TOTAL DIFF 0）：

| 键 | 写入条数 | 机内菜单怎么选 |
| --- | --- | --- |
| `24k_og_100p` | 75 | 3K/4K OG，100p |
| `2kog_120p` | 60 | 2K OG，120p |
| `2kog_120p_1352` | 63 | 2K OG，120p，1352 裁切 |
| `2kog_120p_2x2` | 63 | 2K OG，120p，2x2 像素合并 |
| `2kog_60p` | 105 | 2K OG，60p |
| `3k_cs_120p` | 69 | 3K CS，120p |
| `3k_us_120p` | 69 | 3K US，120p |
| `3kog_100p` | 75 | 3K OG，100p |
| `3kog_100p_exp` | 75 | 3K OG，100p（扩展） |
| `3kog_2880` | 105 | 3K OG 2880 宽 |
| `3kog_2976` | 105 | 3K OG 2976 宽 |
| `cs4k_240` | 147 | 4K CS，240p |
| `cs4k_25p` | 139 | 4K CS，25p |
| `cs4k_83` | 147 | 4K CS，83p |
| `cs6k_25p` | 27 | 6K CS，25p |

约束照旧：`2kog_120p` / `2kog_120p_1352` / `2kog_120p_2x2` / `3kog_2880` / `3kog_2976` / `cs4k_240` / `cs4k_25p` / `cs4k_83` 这批共用同一张传感器表，**彼此互斥，一次只能装一个**；且必须选 10-bit HEVC 4:2:0 才生效。

### 第 4 步 日志

每条命令的收发原文都进第 4 张卡片，带时间戳。「复制日志」可整段拿走贴给客服或贴进 issue。

## 三 构建与校验

```bash
cd tools/webgen
python _emit_payload.py            # 重新生成 dist_web/payload.js（会自检 18 个模块）
python _emit_payload.py --json     # 只打印统计，不写文件
```

输出示例：`prores422=53 ops  native=3 mods  modes=15 mods` / `total 1693 ops` / `verified 18 module(s) byte-identical to mls9txt (1640 ops)`。改过 `mlprores.py` 或 `mls9txt.py` 后重跑一次，不一致会直接 assert 失败，不会静默产出坏载荷。

## 三之二 跨平台支持矩阵（实测结论，不是推测）

页面本身是纯静态 HTML，**任何能跑 Chromium 内核的系统**都能开。差别只在浏览器给不给 USB 权限。

| 平台 | 第 1 步 开串口 | 第 2、3 步 注入 | 触点 |
| --- | --- | --- | --- |
| Windows 10/11 | WebUSB（需 WinUSB 绑定） | WebSerial（系统 COM） | 免安装，`启动网页激活器.bat` 一键起 |
| macOS 14+（Intel / Apple Silicon） | WebUSB | WebSerial（系统 `AppleUSBCDCACMControl`） | 免驱动、免 kext，Chrome/Edge 直接可用 |
| Linux（含 Steam Deck） | WebUSB | WebSerial（需 `dialout` 组） | 免驱动，一条 `usermod` 解决权限 |
| Android 8+（Chrome/Edge） | WebUSB（USB-OTG） | **WebUSB CDC-ACM 兜底** | 需 OTG 转接头；无需 App |
| ChromeOS | WebUSB | WebSerial | 同 Linux |
| iOS / iPadOS（全部浏览器） | 无 | 无 | 苹果不给 WebUSB/WebSerial，无解 |
| Firefox / Safari（桌面） | 无 | 无 | 无解 |

### 安卓为什么也能做第 2、3 步

安卓 Chrome 至今没有 WebSerial。但 `04DA:2370` 的 FF/A0/B0 接口上本来就有一对 bulk 端点，这就是 CDC-ACM 的数据通路。页面的 `transportOpen()` 按这个顺序挑路：

1. 有 `navigator.serial` → 走 WebSerial（桌面默认）。
2. 没有 WebSerial 但有 `navigator.usb` → 复用第 1 步已 claim 的设备句柄，直接 `transferOut/transferIn` 打 bulk 端点（安卓）。
3. 两者都没有 → 明确报错，不会假装能用。

上层是同一套 `swrite()`，所以写入时序、回读校验、命令格式一个字都没变。

### 各平台唯一需要额外动作的地方

- **Windows**：`04DA:2370` 要绑 WinUSB。用 [Zadig](https://zadig.akeo.ie/) → List All Devices → `04DA:2370` → WinUSB → Replace Driver，拔插一次。**千万别动 `04DA:FFFE` 的 usbser**，那是第 2 步的 COM 口。
- **macOS**：什么都不用装。若报 `Failed to open serial port`，是 LUMIX Tether / 照片 / Lightroom / OBS 之一还占着设备，完全退出即可。
- **Linux**：`sudo usermod -aG dialout $USER` 后注销重登；或在 `/etc/udev/rules.d/99-lumix.rules` 里写 `SUBSYSTEM=="usb", ATTR{idVendor}=="04da", MODE="0666"`。
- **安卓**：① 打开系统「OTG 连接」；② 别用纯充电线；③ C-to-C 直连容易被 PD 协商成反向充电，改用「USB 3.0 C-to-A OTG 转接头 + 已验证的 A-to-C 线」。

### 安卓/无 Python 环境怎么起页面

安卓没有 `启动网页激活器.bat`。但页面本身只是静态文件，任何静态服务都行：

```bash
# 方式一：手机自己做热点，电脑起服务后手机访问 http://<电脑IP>:8731/
#   （WebUSB 需要安全上下文，http:// 局域网 IP 在安卓 Chrome 里被当作非安全，会被拒）
# 所以安卓上必须走 localhost 或 https：
```

实测可行的一条：手机开热点 → 电脑连上 → 电脑 `python -m http.server 8731 --bind 0.0.0.0` → 手机 Chrome 打开 `http://<电脑IP>:8731/`。**这条路会失败**，因为安卓 Chrome 把非 localhost 的 http 判为非安全上下文。安卓上真正能用的只有：

1. 用 Termux 在手机上跑 `python -m http.server 8731 --bind 127.0.0.1`，然后 Chrome 开 `http://127.0.0.1:8731/`（localhost 算安全上下文）。
2. 或有任意 HTTPS 静态托管（GitHub Pages 之类），把 `index.html` + `payload.js` 传上去直接访问。

第二种最省事：整个 `dist_web/` 就两个文件，扔任何 HTTPS 静态站即可，安卓、mac、Linux 全通，不改一个字。
## 四 不支持的浏览器

| 浏览器 | WebUSB | WebSerial | 结论 |
| --- | --- | --- | --- |
| 桌面 Chrome / Edge | 有 | 有 | 完整可用 |
| 安卓 Chrome（USB-OTG） | 有 | 无（走 WebUSB CDC-ACM 兜底） | 第 1、2 步都能做 |
| Firefox | 无 | 无 | 不可用 |
| Safari / 任何 iOS 浏览器 | 无 | 无 | 不可用 |

UI 会先探测 `navigator.usb` / `navigator.serial` 并禁用对应按钮，不会让你点了才报错。

## 五 卡加载（已归档，现在不再提供）

**当前版本没有任何按钮走 SD 卡。** 页面第 3 步、`tools/s9direct.py`、`tools/mls9txt.py` 全部是串口直连 `eq` 写 DRAM，不生成卡上文件、不用 `script` 命令、不依赖 XMODEM。SD 卡那整条路径已移到仓库 `archive/sd_activation/`，只作历史留档，**不再维护、不再作为备选**。

归档的实测理由：卡上每行 `script A:\NNNN.TXT` 都要求相机 shell 线程全程存活，一次崩就整段后续作废；而且这种「不报错但也没写进去」比直接报错更贵——多用户反馈的「明明跑了但没生效」就是这一段。直连写每条等回显、整段回读校验，慢（316 条约 48 秒）但结果确定。

下面是归档前追「插卡自动激活」得到的结论，留作记录，原因三条都是实测或读固件得到的硬结论：

1. **相机启动不扫卡**。原厂启动链没有任何「根目录有某文件就执行」的钩子，SD 卡在系统里是存储介质不是启动介质。
2. **串口是 RAM 开关**。`9340=1` 写在 DRAM（`0x680` 偏移的那个 word），断电归零。即使脚本能被自动加载，没有串口也没有通路写这个寄存器。
3. **写入有窗口限制**。`0x11CC5FA74..AA4`（`disp_letterbox_wrapper` 13 条指令）在录制管线起来之后热写，真机实测必断 USB-CDC。所以必须卡在「系统已起来但未进录制管线」的窗口里写。

已经试过并证伪的路线：把 ARM64 载荷包成 S9C1 容器（magic `0x31433959` + FNV-1a32 + 2016 B 上限）塞进卡里，指望 `script` 命令加载。**实测无效** —— `script` 是行导向的文本解释器，按行切碎喂命令表，遇到二进制头吐一屏 `invalid command`。

唯一能真正做到免电脑的路线，是往 eMMC 写一个小 loader，靠原厂启动链「不校验 eMMC 内容」这一点在开机时拉起 `A:\S9AUTO.TXT`。代价：不可逆、写错即变砖、固件升级会被覆盖。性质是**改固件**不是卡载荷，风险不对等，所以没做。

结论：卡这条路走不通，所以现在**根本不做卡**。补丁内容由页面里那份载荷（`dist_web/payload.js`）和 `tools/` 里的生成器统一产出，配置好后每次都要由电脑经串口/WebUSB 下发一次；断电即复原。要免电脑只有改固件一条路，见上。

## 六 恢复原厂

页面第 2 步的「双向无损卸载」只卸载 ProRes。原生菜单和 15 档没有逆向脚本 —— 但它们全在 DRAM，**真正断电（拔电池/关机拔线，不是待机）就全部回到原厂**。这是最干净的恢复方式。

如果只是想让 ProRes 消失又不想断电：点「双向无损卸载」，再在机内菜单把录制文件格式切一次。

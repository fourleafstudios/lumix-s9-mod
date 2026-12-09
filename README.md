# lumix-s9-mod — Panasonic LUMIX DC-S9 (FW 0210) 全画幅解锁与实测归档套件

> ### 🌐 网页激活器（免安装 · 免 Python · 打开即用）
>
> **https://wlxz-v.github.io/lumix-s9-mod/**
>
> Chrome / Edge / 安卓 Chrome 直接打开，四步走完：WebUSB 开串口 → WebSerial 注入 ProRes → 原生菜单 + 15 档（含 4:2:2，可多档一并导入） → 实时日志。
> 本地离线用 `启动网页激活器.bat`（Windows）/ `.command`（macOS）/ `-linux.sh`（Linux）/ `.sh`（Termux）。
> 纯前端，无后端、无上传、无 CDN 依赖；全部补丁字来自 `tools/mlprores.py` 与 `tools/mls9txt.py`，构建期逐字节比对。

> **适用机型**：Panasonic LUMIX DC-S9（机型码 `MC8259`，固件严格锁定 **`0210` / V2.10**，IMX410 传感器 / Socionext Venus Engine AArch64）  
> ### ⚠️ 试验版（探索性）内容警示
>
> 本仓库分两类内容，**请务必分清**：
> 1. **已验证档位（`S0b` – `S13` 共 14 个 + `X422_4K_OG_50p` / `X422_4K_5994p` 共 16 档）**：均已在 DC-S9 真机上实拍并通过 `ffprobe` + 几何/唯一性量化验收，可放心使用（`S13_2kog_60p` 除外，标注「待实拍」）。
> 2. **探索版 · 未实测（`x422_*` 共 16 个，全部在 [`experimental_422_untested/`](experimental_422_untested/)）**：H.264 10-bit 4:2:2 编码路径的试验补丁，**从未在真机上拍过一分钟的片**。默认视作会冻机。已实测 PASS 的两档（`x422_4k_og_50p` / `x422_4k_5994p`）已上移到验证表；其余 16 档含**整条 C4K 线已判定为死路**（见下）。
>
> **试验版最可能出现的异常**：取景冻死（水平仪仍在动）／按录即锁／录制 1–3 秒自动停／绿边与画面错位／成片无索引打不开／SD 卡速不足报错／开机 logo 循环。逐条说明与因应手段见 [`experimental_422_untested/README_422_UNTESTED.md`](experimental_422_untested/README_422_UNTESTED.md#五可能出现的异常逐条读完再动手)。
>
> **万能复原**：关机 → 取下电池 → 等 5 秒 → 装回 → 开机。全部补丁 100% RAM-only，断电即消失，**不写 Flash、不变砖**；代价只是本次拍摄的素材可能不可用。

> **安全底线**：**100% RAM-only**（仅读写易失性 RAM 代码段、数据表与暂存区；**零 Flash / eMMC / EEPROM 写入**；断电扣电池 5 秒即 100% 回归原厂）  
> **归档范围**：收录 **2026-12-07 ~ 2026-12-08** 在真机上经 `ffprobe` / 逐块配对统计 / 锁机位几何对齐 **全部实测通过（PASS）的 5 大方向 / 13 档核心能力**（含 Track E 全画幅 HFR 100/120p 五档），以及同步证伪的物理/固件边界结论。

---

## 一、本日真机验证通过成果总览（14 档真机 PASS + 1 档待实拍）

| 阶段 ID | 所属方向 | 解锁能力 | 机内菜单入口 | 真机实测核心数据（`105_PANA`） | 状态 |
|---|---|---|---|---|---|
| **`S0b_native_menu`** | 原生菜单解锁 | **42 档 ProRes 422/HQ** + **43 档 200–800M All-Intra** + 4K Bank-7 | 原生「录制文件格式」→ `ProRes`；`MOV` 列表底部 → `All-I` | `P1057845`/`P1057846`：**ProRes 4096×2160 @25p `yuv422p10le` 818.0 Mbps**，菜单/录制/回放均正常 | ✅ PASS |
| **`S1_nr0_full`** | 0% NR & 0% 锐化 | **28 条指令 / 11 个 ISP 阶段**全链路关降噪与锐化（修复 `ALPHASEL=1`） | 武装后切换一次 Photo Style 触发 ISP 重载 | 受控同机位 A/B（`P1057853` vs `P1057854`，scene diff=3.35，1056 块配对）：**时间域噪声中位 1.276×、平坦区 p90 1.680×**；**梯度锐度 0.914×、Laplacian p99 0.812×** | ✅ PASS |
| **`S2_cs6k_25p`** | 6K CinemaScope | **6K 宽银幕 `5952×2512` @ 24/25/30p**（全幅 2.37:1） | `MOV · 6K (5952×3968) 25p/24p/29.97p` 10-bit HEVC | `P1057855`：**HEVC `5952×2512` @25p** `yuv420p10le` **198.9 Mbps**（比例 **2.3699:1**） | ✅ PASS |
| **`S3_cs4k_25p`** | 4K CinemaScope | **4K/C4K 宽银幕 `3840×1600` / `4096×1728` @ 24/25/30p**（解决历史停录卡死） | `MOV · 4K/C4K 25p/24p/29.97p` 10-bit HEVC 4:2:0 | `P1057856`：**HEVC `4096×1728` @25p** `yuv420p10le` **151.8 Mbps**（比例 **2.3704:1**），正常起停回放 | ✅ PASS |
| **`S4_cs4k_240`** | 4K CinemaScope HFR | **4K/C4K 宽银幕 `3840×1600` / `4096×1728` @ 48/50/60p**（全宽 11-bit `drv=0x0C`） | `MOV · 4K/C4K 50p/48p/59.94p` 10-bit HEVC 4:2:0 | `P1057857`：**HEVC `4096×1728` @50p** `yuv420p10le` **196.9 Mbps**（288 帧 / 5.76s，354 MP/s） | ✅ PASS |
| **`S5_cs4k_83`** | 4K XPan 满宽 8:3 | **4K/C4K XPan `3840×1440` / `4096×1536` @ 48/50/60p**（100% 满宽 5952） | `MOV · 4K/C4K 50p/48p/59.94p` 10-bit HEVC 4:2:0 | `P1057858`：**HEVC `4096×1536` @50p** `yuv420p10le` **196.4 Mbps**（比例 **2.6667 = 8:3**） | ✅ PASS |
| **`S6_3kog_2880`** | 3K Open Gate | **3K Open Gate `2880×1920` @ 48/50/60p**（2×2 Binning 12-bit 黄金安全档） | `MOV · 4K (3840×2160) 50p/59.94p/48p` 10-bit HEVC 4:2:0 | `P1057860`：**HEVC `2880×1920` @50p** `yuv420p10le` **196.3 Mbps**（比例 **1.500 = 3:2**） | ✅ PASS |
| **`S7_3kog_2976`** | 3K Open Gate（核心） | **3K Open Gate `2976×1984` @ 48/50/60p**（精确 6K÷2，全幅 2×2 Binning 12-bit） | `MOV · 4K (3840×2160) 50p/59.94p/48p` 10-bit HEVC 4:2:0 | `P1057866` vs 锁机位原厂 6K `P1057865`：**`2976×1984` @50p 197.1 Mbps**；**FOV `k=1.010`、匹配分 `0.981`、中心偏移 `(-0.2%, -0.2%)`**，SIFT 仿射 `sx/sy=1.0214` → **真全幅方形像素 3:2**（彻底摆脱原厂 4K50p 的 1.49× APS-C 裁切） | ✅ PASS |
| **`S8_2kog_120p`** | Track E / 2K Open Gate | **2K Open Gate 1920×1280 @ 100/119.88p**（全幅 3×3 Binning 11-bit，`drv=0x06`） | `MOV · FHD 119.88p (0x0177) / 100.00p (0x00FB)` 10-bit HEVC 4:2:0 150M | `P1057884.MOV`：**HEVC `1920x1280` @100p** `yuv420p10le` **65.9 Mbps**（672 帧 / 6.72s，245.8 MP/s）；**CLAHE-SIFT `k=sx/sy`=`1.0000`**（175 内点）、97/100 唯一帧（MAD 0.8） | ✅ PASS |
| **`S9_3k_cs_120p`** | Track E / 3K CinemaScope | **3K 宽银幕 2880×1152 @ 100/119.88p**（全幅 2×2 原生 HFR 11-bit，`drv=0x17`，裁切 5760×2304） | `MOV · FHD 119.88p (0x0177) / 100.00p (0x00FB)` 10-bit HEVC 4:2:0 150M | `P1057885.MOV`：**HEVC `2880x1152` @100p** `yuv420p10le` **114.6 Mbps**（480 帧 / 4.8s，331.8 MP/s）；**CLAHE-SIFT `k=sx/sy`=`1.0000`**（474 内点）、100/100 唯一帧（MAD 1.52） | ✅ PASS |
| **`S10_3k_us_120p`** | Track E / 3K UltraScope | **3K 超宽 2880×960 @ 100/119.88p**（全幅 2×2 原生 HFR 11-bit，`drv=0x17`，裁切 5760×1920） | `MOV · FHD 119.88p (0x0177) / 100.00p (0x00FB)` 10-bit HEVC 4:2:0 150M | `P1057886.MOV`：**HEVC `2880x960` @100p** `yuv420p10le` **106.7 Mbps**（576 帧 / 5.76s，276.5 MP/s）；**CLAHE-SIFT `k=sx/sy`=`1.0000`**（474 内点）、100/100 唯一帧（MAD 1.7） | ✅ PASS |
| **`S11_24k_og_100p`** ⚠️**已下架** | Track E / 2.4K Open Gate | **2.4K Open Gate 2400×1600 @ 100.00p**（全幅 2×2 11-bit `drv=0x09` + 自定义时序 `hmax=448 / vmax=2142 / ws5=60`） | `MOV · FHD 100.00p (0x00FB)` 10-bit HEVC 4:2:0 150M（PAL） | `P1057892.MOV`：**HEVC `2400x1600` @100p** `yuv420p10le` **111.1 Mbps**（1104 帧 / 11.04s，384.0 MP/s）；**CLAHE-SIFT `k=sx/sy`=`1.0000`**（405 内点）、100/100 唯一帧（MAD 1.66） | ✅ PASS |
| **`S12_3kog_100p`** | Track E / 3K Open Gate 旗舰 | **3K Open Gate 2880×1920 @ 100.00p**（全幅 2×2 11-bit `drv=0x09`，553 MP/s 单核甜点，`hmax=448 / vmax=2142 / ws60`） | `MOV · FHD 100.00p (0x00FB)` 10-bit HEVC 4:2:0 150M（PAL） | `P1057894.MOV`：**HEVC `2880x1920` @100p** `yuv420p10le` **40.7 Mbps**（1056 帧 / 10.56s，553.0 MP/s）；**CLAHE-SIFT `k=sx/sy`=`1.0000`**（405 内点）、100/100 唯一帧（MAD 1.39） | ✅ PASS |

| **`S13_2kog_60p`** | Track D / 2K Open Gate | **2K Open Gate 1920×1280 @ 48/50/60p**（全幅 3:2，UHD 路径 2×2 Binning 12-bit `drv=0x08`） | `MOV · 4K (3840×2160) 50p/59.94p/48p` 10-bit HEVC 4:2:0 | 离线编译 **110 qword**（102 固件 + 8 Scratch，与 `S6`/`S7` 同构，二者均已真机 PASS）；成片待落 | ⏳ 待实拍 |
| **`X422_4K_OG_50p`** | Track X4 / H.264 10-bit 4:2:2（编码器标准几何） | **4K Open Gate 3840×2160 @ 50p**（编码器保持原厂 UHD50 几何，传感器 5952×3968 3:2 裁切压入 16:9，回放纵向压扁） | `MOV · 4K (3840×2160) 50p · H.264 10-bit 4:2:2 · 200M`，切走再切回 | `P1057915.MOV`：**H.264 High 4:2:2 `3840x2160` @50p** `yuv422p10le` **199.5 Mbps**（480 帧 / 9.6s）；SAR 1:1（`-aspect 3:2` remux → 27:32 / 3:2） | ✅ PASS |
| **`X422_4K_5994p`** | Track X4 / H.264 10-bit 4:2:2（编码器标准几何） | **4K Open Gate 3840×2160 @ 59.94p**（3:2 全幅 5952×3968 压入 16:9，取景边界与 6K OG 一致；回放需 `-aspect 3:2` remux；像素率 497.2 MP/s = 原厂编码器已验证上限 1.00×） | `MOV · 4K (3840×2160) 59.94p · H.264 10-bit 4:2:2 · 200M [NTSC]`，切走再切回 | `P1057925.MOV`：**H.264 High 4:2:2 `3840x2160` @59.94p** `yuv422p10le` **190.5 Mbps**（540 帧 / 9.0s，`60000/1001`），`status` **OTHER 0** | ✅ PASS |
> **Track E 实拍状态**：五档已全部真机 PASS（`S8` - `S12`），量化复验见 [`evidence/2026-12-08_hfr_verify.md`](evidence/2026-12-08_hfr_verify.md)；Plan B `S13_2kog_60p`（1920×1280 @48/50/60p）仍未实拍。

> **Plan B = `S13_2kog_60p`（待实拍）**：`1920×1280 @48/50/60p`，复用已验证全幅几何的 UHD 路径（`_build_3kog`，与 `S6`/`S7` 同一 P06/P09 补丁族，离线编译 110 qword）；已注册进总控：`mlmood.py install S13_2kog_60p --port COM3`。

### 色度采样硬约束：哪些档**只能**选 10-bit HEVC 4:2:0

> 补丁只重写了 **HEVC 10-bit 4:2:0 LongGOP** 的 `DESC` 与 `TILE` 行（`0x11D5509C0` / `0x11D560DA0` / `0x11D6276E8` 一带），**4:2:2 编码路径仍是原厂 3840x2160 配置**。所以选错质量条目 = 自定义分辨率撞上原厂 4:2:2 切片与码率表 -> 取景冻死 / 按录即锁。

| 档位组 | 允许的采样格式 | 误选后果 | 实拍证据 |
|---|---|---|---|
| `S2` - `S13`（12 档自定义几何/帧率） | **只能 10-bit HEVC 4:2:0** | 取景冻死（水平仪仍在动）/ 按录即锁 / 录 1-3 秒停录 | `P1057860` / `P1057892` 等全部 `hevc / yuv420p10le` |
| `S0b_native_menu`（ProRes 422/HQ 42 档 + 200-800M All-Intra） | **只有 4:2:2**（原厂表内**无** 4:2:0 ProRes 条目） | 此档不存在 4:2:0 可选，无需担心 | `P1057845/P1057846`: `prores / yuv422p10le` 818.0 Mbps |
| `S1_nr0_full`（28 点 ISP，0% NR/锐化） | 与采样**无关** | 无 | `P1057853/P1057854`: `h264 / yuv422p10le` 150M 亦可 |

成片一条命令定生死（`S2`-`S13` 必须出现 `yuv420p10le`）：

```bash
ffprobe -v error -select_streams v:0 -show_entries stream=codec_name,profile,pix_fmt -of default=nw=1 CLIP.MOV
# 正确: codec_name=hevc  profile=Main 10  pix_fmt=yuv420p10le
# 若为 yuv422p10le 且档位属于 S2-S13 -> 选错质量条目，立刻停录，扣电池 5 秒复原
```

机内判别：质量条目文字必须带 **`4:2:0`**（本项目所有自定义档的菜单锚点都写作「... 10-bit HEVC 4:2:0 ...」）；只写 `4:2:2` / All-Intra 的条目对 `S2`-`S13` 一律不可用。

### 拍什么档 → 机内画质选哪条（模式对照表）

> **一句话规则**：先按「我想拍的分辨率/帧率」找左列，再照「机内画质设置」一列把菜单点到位。**选错这一列 = 冻机或停录**（见下一节色度采样硬约束）。
> 表中「切走再切回」= 在机内菜单切到别的画质条目再切回来一次，迫使 `calc_crop` 与编码器 DESC 重算，不切则沿用原厂几何。

| 想拍的档 | 输出规格 | **机内画质设置（必须照此选）** | 制式 | 附加开关 |
|---|---|---|---|---|
| `S2_cs6k_25p` | 6K 宽银幕 5952×2512 | **MOV · 6K (5952×3968) 25p/24p/29.97p · 10-bit HEVC 4:2:0** | 任意 | 切走再切回 |
| `S3_cs4k_25p` | 4K/C4K 宽银幕 3840×1600 / 4096×1728 | **MOV · 4K/C4K 25p/24p/29.97p · 10-bit HEVC 4:2:0**（**勿选 H.264 4:2:2**） | 任意 | 切走再切回 |
| `S4_cs4k_240` | 同上 @ 48/50/60p | **MOV · 4K/C4K 50p/48p/59.94p · 10-bit HEVC 4:2:0** | 任意 | 切走再切回 |
| `S5_cs4k_83` | 4K XPan 8:3 3840×1440 / 4096×1536 | **MOV · 4K/C4K 50p/48p/59.94p · 10-bit HEVC 4:2:0** | 任意 | 切走再切回 |
| `S6_3kog_2880` | 3K Open Gate 2880×1920 @ 48/50/60p | **MOV · 4K (3840×2160) 50p/59.94p/48p · 10-bit HEVC 4:2:0** | 任意 | 切走再切回 |
| `S7_3kog_2976` | 3K Open Gate 2976×1984 @ 48/50/60p | **MOV · 4K (3840×2160) 50p/59.94p/48p · 10-bit HEVC 4:2:0** | 任意 | 切走再切回 |
| `S13_2kog_60p`（待实拍） | 2K Open Gate 1920×1280 @ 48/50/60p | **MOV · 4K (3840×2160) 50p/59.94p/48p · 10-bit HEVC 4:2:0** | 任意 | 关闭 E-防抖；切走再切回 |
| `S8_2kog_120p` | 2K Open Gate 1920×1280 @ 100 / 119.88p | **MOV · FHD 119.88p（0x0177）或 100.00p（0x00FB）· 10-bit HEVC 4:2:0 150M** | 100p 需 **PAL** | 关闭 E-防抖；切走再切回 |
| `S9_3k_cs_120p` | 3K 宽银幕 2880×1152 @ 100 / 119.88p | **MOV · FHD 119.88p（0x0177）或 100.00p（0x00FB）· 10-bit HEVC 4:2:0 150M** | 100p 需 **PAL** | 关闭 E-防抖；切走再切回 |
| `S10_3k_us_120p` | 3K UltraScope 2880×960 @ 100 / 119.88p | **MOV · FHD 119.88p（0x0177）或 100.00p（0x00FB）· 10-bit HEVC 4:2:0 150M** | 100p 需 **PAL** | 关闭 E-防抖；切走再切回 |
| ~~`S11_24k_og_100p`~~ ⚠️**已下架（恶性 bug）** | 2.4K Open Gate 2400×1600 @ 100.00p | **MOV · FHD 100.00p（0x00FB）· 10-bit HEVC 4:2:0 150M** | 必须 **PAL** | 关闭 E-防抖；切走再切回 |
| `S12_3kog_100p` | 3K Open Gate 2880×1920 @ 100.00p | **MOV · FHD 100.00p（0x00FB）· 10-bit HEVC 4:2:0 150M** | 必须 **PAL** | 关闭 E-防抖；切走再切回 |
| `S0b_native_menu` | 原生 42 档 ProRes 422/HQ + 43 档 200–800M All-Intra | **录制文件格式 → ProRes**；或 **MOV 列表底部 200M–800M · 10-bit 4:2:2 All-Intra** | 任意 | 武装后切一次系统频率/录制格式刷新菜单 |
| `S1_nr0_full` | 任意画质（只改 ISP，不动编码） | 任意（建议 ProRes 818M 或 4K 25p 150M） | 任意 | **武装后切一次 Photo Style**（Standard→V-Log→Standard） |

> **读表要点**：左列是「实际能拍出什么」，右列是「相机以为自己在拍什么」。相机永远以为自己在拍最普通的那个档——这正是自定义分辨率能生效的前提：挂靠的菜单条目决定编码器走哪条管线与哪套时序。

### 本日同步证伪的边界结论（详见 [`docs/05_已验证边界与不可行结论.md`](docs/05_已验证边界与不可行结论.md)）

> 成功 / 失败 / 挂起的三段完整台账见 [`docs/23_实验记录_成功·失败·挂起.md`](docs/23_实验记录_成功·失败·挂起.md)：§1 可交付档位、§2 逐档判死的负向边界与根因、§3 未上机的挂起候选池。
- **Live View 钩子热写限制**：运行期向 `0x11CC5FA70`（`disp_letterbox_wrapper`）热写会触发 USB-CDC 掉线重枚举；本套件统一默认 **`--no-lv`**（只改录制管线，100% 稳定，成片比例严格正确）。
- **~~Open Gate 100/120p 物理不可行~~ -> v1.1.0 已推翻**：原结论（FHD HFR 感光窗口锁死 16:9 / 1080 行）系补丁不完整所致：缺 PAL 100p LUT `slot 50`、`calc_crop` 只改部分点位、未给 `drv=0x09` 写自定义时序。补全后 **`S8–S12` 五档全部真机 PASS**，`k=sx/sy` 均为 `1.0000`，详见 [`docs/05`](docs/05_已验证边界与不可行结论.md) 第二节复盘。
- **机内 ProRes RAW & CDNG 物理/内核不可行**：固件表虽保留 52 条 `codec=10` ProRes RAW 与 8 条 `codec=12` CDNG，且 `RAW_RCM=300MB` + `bIsProResRAW=1` + 全部 7 个 Gate 均可满足，但原生 4K（`res=11`，512M/1024M 环、600M/1106M 码率）一按录制编码器管线即死锁冻帧；3K（`res=23`）菜单不可达；强改 `res_id`（11→23）触发模式自洽校验拒绝（提示「请关闭相机重新打开」）；`RAW_DNG=0MB`。结论：S9 编码器/内核层未实现机内 Bayer→RAW 管线。

---

## 二、快速开始

### 1. 离线预检（无需连接相机）

```bash
python -X utf8 tools/mlmood.py preflight
```

> 离线预检会自动定位自备的 DC-S9 FW 0210 分区镜像（`P05` / `P06` / `P09`，详见 [`firmware/README.md`](firmware/README.md)），对全部补丁地址执行**原厂字节逐字核对 + ARM64 反汇编校验**。

### 2. 查看全部已验证通过档位

```bash
python -X utf8 tools/mlmood.py list
```

### 3. 连接相机并安装 / 查询 / 复原

```bash
# 安装原生菜单（42 档 ProRes 422/HQ + 43 档 200-800M All-I）
python -X utf8 tools/mlmood.py install S0b_native_menu --port COM3

# 安装真 0% NR & 0% 锐化（安装后切一次 Photo Style 触发 ISP 重载）
python -X utf8 tools/mlmood.py install S1_nr0_full --port COM3

# 安装核心全画幅 3K Open Gate 2976x1984 @ 48/50/60p（默认 --no-lv）
python -X utf8 tools/mlmood.py install S7_3kog_2976 --port COM3

# 安装 Track E 全画幅 HFR（一次只武装一档，PAL 制式）
# 3K Open Gate 2880x1920 @100p - 553 MP/s 单核甜点，优先
python -X utf8 tools/mlmood.py install S12_3kog_100p   --port COM3
# 2.4K Open Gate 2400x1600 @100p / 3K 宽银幕 2880x1152 @119.88p
python -X utf8 tools/mlmood.py install S11_24k_og_100p --port COM3
python -X utf8 tools/mlmood.py install S9_3k_cs_120p   --port COM3

# 安装 4K CinemaScope 4096x1728 @ 50p / 4K XPan 8:3 / 6K CS
python -X utf8 tools/mlmood.py install S4_cs4k_240 --port COM3
python -X utf8 tools/mlmood.py install S5_cs4k_83  --port COM3
python -X utf8 tools/mlmood.py install S2_cs6k_25p --port COM3

# 查询状态 / 单档复原 / 全部复原
python -X utf8 tools/mlmood.py status  S7_3kog_2976 --port COM3
python -X utf8 tools/mlmood.py restore S7_3kog_2976 --port COM3
python -X utf8 tools/mlmood.py restore-all          --port COM3
```

> **重要操作纪律**：
> 0. **Track E（`S8–S12`）另有更严纪律**：一次只武装一档、PAL 制式、安装后必须切一次画质迫使 `calc_crop` 重算，详见 [`docs/03`](docs/03_操作指南与模式速查.md) 第二节第 4 小节。
> 1. 切换模式类补丁（`S2–S7`）前，请先 `restore` 上一个模式或**真断电扣电池 5 秒**（仅拨电源开关/插拔 SD 卡可能不会清 RAM！）。
> 2. 武装 `S2–S7` 后，务必在机内菜单**切到其他画质再切回来一次**，迫使传感器 LUT 与 ISP 裁切矩阵重载。
> 3. 武装 `S1_nr0_full` 后，务必切换一次 **Photo Style**（如 Standard → V-Log → Standard），迫使 ISP setup+tuning 函数重跑。
> 4. `S3–S5` 4K/C4K CinemaScope 必须选 **10-bit HEVC 4:2:0**（切勿选 H.264 4:2:2）。

---

## 三、文档与目录导航

```text
lumix-s9-mod/
├── README.md                                  # 本文件：成果总览与快速开始
├── CHANGELOG.md                               # 版本与归档记录 (v1.2.0)
├── LICENSE                                    # MIT 开源许可
├── THIRD_PARTY_NOTICES.md                     # 第三方声明与致谢
├── requirements.txt                           # 依赖清单（运行零依赖）
├── docs/
│   ├── 01_技术原理与实现方法.md                # 四大通过方向的固件机制与架构详解
│   ├── 02_真机验证成果与实测台账.md            # 全量 ffprobe / NR A/B / 锁机位 FOV 实测数据
│   ├── 03_操作指南与模式速查.md                # 完整上机流程、避坑纪律与故障排查
│   ├── 04_补丁地址与字节对照表.md              # P05/P06/P09 地址、机器码、反汇编与 SCRATCH 地图
│   ├── 05_已验证边界与不可行结论.md            # LV 热写 / OG 100-120p 复盘 / ProRes RAW / CDNG 证伪记录
│   └── 23_实验记录_成功·失败·挂起.md           # 成功/失败/挂起三段台账（自动生成，二次开发必读）
├── tools/
│   ├── mlmood.py                              # 统一总控 CLI（13 档已验证 PASS + 1 档待实拍）
│   ├── fw_locate.py                           # P05/P06/P09 固件自动定位器
│   ├── mlunlock_s9.py                         # [S0b] 原生 ProRes + All-I 菜单解锁
│   ├── mlnr0_v2.py                            # [S1]  28 点 0% NR & 0% 锐化全链路
│   ├── mlmode_s9.py                           # [S2-S12] 全画幅 CS / XPan / 3K OG + HFR 统一引擎
│   ├── mlprores.py / mlconsole.py / mlbin.py  # 串口传输层与载荷工具
│   ├── mlservice.py / mlusb.py                # 冷机服务模式临时串口开启
│   └── analysis/                              # 8 个量化验收脚本（NR/FOV/Affine/HFR/文档同步）
├── data/
│   ├── verified_modes_manifest.json           # 机器可读的实测成果与实拍文件台账
│   └── patch_inventory.json                   # 机器可读的补丁地址与 SCRATCH 分区清册
├── firmware/
│   └── README.md                              # 自备 FW 0210 分区镜像说明（不入库）
└── evidence/
    ├── 2026-12-07_08_实测验收原始记录.md       # 经纠偏的真机实测完整流水账
    ├── 2026-12-08_TrackE_HFR_验收记录.md        # Track E 五档验收原始记录（含复现命令）
    ├── 2026-12-08_hfr_verify.md / .json          # hfr_verify.py 机器可读复验产物
    └── 2026-12-08_hfr_verify.jpg                 # 五档首帧接触印相（正圆复核）
```

---

## 四、安全铁律

1. **严格锁定 `DC-S9` + `FW 0210`**——每次连接串口前均自动校验 `version` 回显，并在写入前对每个目标 qword 做原厂字节 Preflight 校验，不符即中止。
2. **100% RAM-only**——绝不写 Flash、eMMC 或 EEPROM（严格避开 `0x10F810000..0x10F9163FF`）；任何异常只需关机扣电池 5–10 秒即可 100% 恢复原厂。
3. **本仓不附带任何厂商固件二进制**——离线校验所需 P05/P06/P09 由设备所有者自行从官方 2.10 固件提取。

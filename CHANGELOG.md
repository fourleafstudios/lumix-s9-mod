## 2026-12-10 · 双程证明法（B 路线）：可逆性从「先装后验」变成「验的同时清风险」

- **背景**：docs/33 证伪了 cave 落点（`0x11E5B3C00` 有 13 个原厂置零字节，软复位后不变），也证伪了死指令尾巴作为钩子（`0x11C4670E0` 装上了但 44 s 不触发）。A（找真空闲窗口）+ B（找会被触发的钩子）合并成一条工程路线：**双程证明法**。
- **机制**：先让补丁以纯观察者形态（kind=0，只写 sentinel，不改运行结果）证明「钩子所在的代码路径在正常开机时会被走到」，再让 tail 调用 `session restart` 使同一次启动里钩子进入第二次 —— 第二次触发时写快手快照并让原厂代码走完，相机几秒内进入服务模式，官方 `.UPD` 可正常刷写。**官方刷写器一旦开始写，就同时证明了可逆性并覆盖了我们塞在 `0x2CC0000` 的 98 字节。**
- **三个新能力（`tools/mlcave.py` 扩到 8 子命令）**：
  1. `windows` — 按 Venus 内存图算出 3 个结构上空闲的 DRAM 区：`0x11F4D6000..0x11F4E6000`（p09 上方 64 KiB）、`0x11E5C0000..0x11E5C1000`（ctu-array 上方 4 KiB）、`0x11C000000..0x11C001000`（p06 下方 4 KiB）。旧候选 `scratch-head` / `p09-gap` 被判为落在 p06/p09 镜像内、`s9c1-legacy-tail` 撞 fw21-loader 邮箱。
  2. `probe --va LO --len N` — 真机三步取证：读满全部 qword → `340=2` 软复位后回读 → `version`/`ls`/`isp` 业务活动后回读，只有三轮全 ALL-FF 才判 CLEAN。这是 docs/33 第四条判据的自动化。
  3. `gen --tail VA` — cave 支持在返回前 `blr` 进一个 tail 例程。tail 读 `A:\S9EQPTR.TXT`（每行 `va value`，hex16），解析成 96 条记录，按 `[0x11E5B3F00+0x30]` 分派 6 种行为（0 空操作 / 1 写快照 / 2 会话重启 / 3 快照+日志 / 4 装 arming 钩子 / 5 快照+重启）。
- **钩子站点从「死尾巴」换成「活路径」**：`gen` 现在接受非 B 站点。`0x11C774A24`（`bl 0x11C76E910`，ProRes 派发器）改写后用 `blr x16` 重放原指令再 `b site+4`，语义与原厂逐条等价。实测产出 84 B cave / 12 条 eq 行。
- **写文件地址修正（重要）**：`WRITE_FILE` 从猜的 `0x11CB249A0` 改成 `0x11CB24620`。二者是同一模板的两个实例：read 是 `mov w3,#0 / mov w2,#2 / bl 0x11cb23bf0`，write 是 `mov w3,#1 / mov w2,#3 / bl 0x11cb23c50`；`0x11CB249A0` 实际是链表摘除函数（`w0=#0xb` 互斥锁包装）。
- **capstone 自检的数据区识别放宽**：`Asm64.finish()` 原来只把 `Lpath*` 标签当数据起点，导致 tail 的 `Lptrpath` / `Lsnappath` 被当代码反汇编后报 `bad insn`。现在接受 `Lpath/Lptr/Lsnap/Llist` 四个前缀。
- **selftest 加第 2 段**：`plan(0x11C774A24, 0x11E5B3700)` → unicorn 从站点起跑 → 经 cave 的 `blr` 重放到 `0x11C76E910` 的 `ret` → 回 cave → `blr` 进 tail 的 no-op 分支 → `b site+4` 的 `ret`。判据：marker 写入、SP 归位 `0x100001000`、非法访存 0 次，**PASS**。第 1 段（B 站点）仍 PASS。
- **编码坑（勿回退）**：`Asm64.finish()` 默认 `va_base=0`，`b`/`bl`/`adr` 的位移全按 0 算 —— cave 与 tail 都必须传真实基址。`bl` 重放不能用 `word32(原词)`，因为位移以自身 PC 为基准会跳到错处；必须解 `imm26` 算绝对地址再 `mov_imm(16) + blr(16)`，且 `pc_va` 用**原站点**而非 cave 内地址。
- **文档**：新增 `docs/34_双程证明法_可逆性实验设计.md`（9250 B）：为什么原 G5 太贵 / 两次触发一次刷写 / 三态结果表 / 两个必证假设 H1 H2 / tail 的 6 种 kind / 快照二进制格式 / 四条判据扩到六条 / 四步执行顺序（0–3 零风险，4 是唯一不可逆但也是恢复动作）/ 与 docs/17 判定的关系 / 五项未验证清单 / 当前机器状态。
- **裁决更新**：步骤 0–3 全过 → G5 成本压到「一次愿赌服输的官方刷写」，P(fatal) 从 10–20% 降到由官方刷写器历史失败率决定（< 1%），**有条件接受**；步骤 1 或 2 失败 → 补丁进不了运行期，退回 SD 文本方案，**原裁决不变**。
## 2026-12-10 · cave 普查（ROM 无洞）+ RAM-cave 生成器落地

- **普查结论**：扫 P06（36,127,440 B）+ P09（8,257,536 B）全部字节，找 4 字节对齐、≥256 B 的全零段：P06 得 1374 段（最大 155,796 B），P09 得 11 段（最大 32,780 B）。逐个反汇编两端边界后判定 **全部不能落代码** —— P06 的零段全部夹在 LUT/系数表之间（两端是 `d6af d6af fcbf fcbf` 这类 16 位配对样本），P09 的零段前后都是活指令。与 gh7-unlocker 的 ROM cave 条件不同：GH7 镜像里有编译器对齐填充，S9 没有。
- **真正的产出是 198 条「死指令尾巴」**：无条件 `b` / `br xN` 后紧跟 ≥16 B 零区的位置。其中 P06 `0x11C4670E0`（`0x17FFFFCB` = `b 0x11C46700C`，后随 4092 B 零）是最干净的钩子点 —— 它本身是函数尾跳，改成 `bl` 再跳回语义不变。
- **新工具 `tools/mlcave.py`**（五个子命令）：`scan`（扫零段 → `data/cave_map.json`）、`dead`（找死指令尾巴 → `data/cave_dead.json`）、`verify --va`（反汇编边界体检）、`gen --hook --cave`（输出 cave 的 `eq` 行 + 钩子改写 + 回滚行）、`selftest`（unicorn 端到端仿真）。
- **RAM cave 落点**：`0x11E5B3C00..0x11E5B3FFF`（MDP 读入缓冲 `0x11E5AB400` 的尾巴 1 KiB，`mls9emmcd` 实际只用前 35 KiB）+ 备选 `0x11E5AA800..0x11E5AA8FF`。已明确排除：状态块 AB000、LIST 读入 AB200、MDP 缓冲 AB400..B3BFF、菜单表 B4000、CTU 数组 B6000。
- **selftest PASS**：`gen --hook 0x11C4670E0 --cave 0x11E5B3C00` 产出 44 B cave（`stp` 保 LR → `mov x9,'S9CV'` → `mov x10,0x11E5B3F00` → `str w9` → `dc cvac` → `dsb sy` → `ldp` → `b 0x11C46700C`）+ 钩子 `0x17FFFFCB → 0x948532C8`（`bl 0x11E5B3C00`）。unicorn 从 `0x11C4670E0` 起跑：marker 写入正确、SP 归位、PC 命中 `0x11C46700C`、非法访存 0 次。
- **编码坑（已在代码里自检）**：`enc_b` 曾经把 `cave_va + len(buf)` 当返回地址，但 `b` 的 PC 基准是它自己的地址而不是末尾，差 4 字节就跳到 `0x12C46700C`。现在 `enc_b/enc_bl` 都带「编码后解回来必须等于目标」的断言。另：`Asm64.finish()` 必须先跑完 fixup 再追加裸指令，否则 buf 长度算错。
- **文档**：新增 `docs/32_cave普查结果_S9代码洞.md`（普查数据表、四个 P09 候选逐个体检、三个可行落脚点、上真机三条纪律）。
- **未动真机**：全部改动是离线扫描 + 仿真。真机第一步仅「装 cave 不改钩子」+ `call` 一次看 marker，且需先 24 小时静置观察 `0x11E5B3C00` 是否被原厂代码周期写入。
## 2026-12-10 · X422_4K_5994p 真机实测 PASS（4K 60p 10-bit 4:2:2）

- **真机跑通**：`x422_4k_5994p` → `P1057925.MOV` = H.264 **High 4:2:2** `3840x2160` @**59.94p** `yuv422p10le` **190.5 Mbps**，540 帧 / 9.0s，230,112,777 B，起停正常。像素率 497.2 MP/s = 原厂编码器已验证上限 1.00×。
- **几何判决（4K Open Gate）**：取景边界与同机位 6K OG 完全一致（用户目视确认）。像素级判定：6K OG 整幅非等比压入 3840×2160 后与 4K 直出帧 `mean_abs_diff=4.69 / rms=7.52`，而中心裁切后为 `23.95 / 27.47`（差 5 倍）。故本档是 **3:2 全幅压入 16:9 的 OG 变形**，与 `x422_4k_og_50p` 同一几何，仅帧率不同。原厂封装标 SAR 1:1 / DAR 16:9，回放需 `ffmpeg -c copy -aspect 3:2` remux 成 SAR 27:32 / DAR 3:2。
- **修正记录**：首次核实曾据「同宽缩放高度差 18.4%」误判为等比裁切 —— 该推导不成立（同取景下压缩与裁切都会产生高度差），已改用逐像素对照并更正 README / docs26 / `mlmood.py` / 网页 `MODE_SPEC` 四处措辞。
- **验收门修正**：`status` 的 `OTHER == 0` 是本引擎「编码器全盘接受」的判据。失败轮次分别为 `OTHER 5`（C4K 按录即锁）与 `OTHER 8`（25p 配 60 帧 GOP 按录重启）。本档 `PATCHED 37 / STOCK 77 / OTHER 0`。
- **C4K 路径判死**：整条 C4K（4096×2160）分支（`x422_c4k_25p` / `x422_c4k_50p` / `x422_cs4k_*`）在本机上会触发 `0x11E5B6180` 按位否决（`0xfffdffbfffffffff`）并锁死退录。此后 4K 一律走 UHD 3840×2160 几何路径。
- **GOP 时序铁律**：`0x11E5B6000`–`0x11E5B60C8` 是合成时序块（`0x3c`=60 = GOP 长度）。`_5994P_` 时序集不可挪用给 25p/29.97p/50p 档，否则编码器越界 panic 硬复位。
- **工具收编**：`mlmode_s9_422_exp.py` 新增 `VERIFIED_422_MODES` 注册表（含证据文件名与实测参数），文件头免责声明改为「除注册表外均未实测」；`mlmood.py` 新增稳定档 `X422_4K_5994p`（Track X4），`mlmood.py list` 显示「16 档未测 + 2 档已 PASS」。
- **网页激活器同步**：`tools/webgen/_emit_payload.py` 的 `EXTRA_422` 由 1 档扩到 2 档（`x422_4k_og_50p` + `x422_4k_5994p`）→ `dist_web/payload.js` g2 由 15 档增至 **16 档**（1660 ops，19 module byte-identical 自检通过）；`_app.js` 的 `MODE_SPEC` 新增 `x422_4k_5994p` 条目；`_sync_inline.py` 同步内联脚本（76876 B，`node --check` OK）→ `dist_web/index.html` 95099 B；`dist_s9_web.zip` 重打包（index.html 95099 B + payload.js 9220 B，旧版备份 `dist_s9_web.zip.bak`）。
- **SD 卡同步**：`tools/mls9txt.py build --x422` 重生成 18 张 `S9_X422_*.TXT` + `S9AUTO_X422.TXT`；`mls9txt.py verify` = **5747 commands, 0 BAD**。`S9_X422_4K_5994P.TXT` 23 行 / 688 B 与原 payload 逐字节一致。
- **文档**：README 验证表新增 `X422_4K_5994p` 行（共 16 档）；新增 `docs/26_4K60_422_真机实测_C4K死路与GOP时序铁律.md`（三轮轨迹、内存指纹、时序块地址表、复现步骤、物理边界）。
- **串口修复（环境）**：`CreateFile(\\.\COM3) failed: 5` 根因是 usbser 驱动未完成启动 + 重启后 `SERIALCOMM` 与枚举键残留。以 `ConfigFlags=0x24`（`CONFIGFLAG_REINSTALL|CONFIGFLAG_FAILEDINSTALL`）+ `pnputil /scan-devices` 强制重配解决，旧枚举键备份 `tmp/usbser_backup.reg`。

## 2026-12-08 · 修复「连接并只读校验」在设备已进串口时报「找不到兼容设备」

## 2026-12-09 · 网页激活器新增「多档一并导入（一个帧率一档）」

- 第 3 步多选区：按原厂档位分组的勾选列表（`#multiList`）+ 全选/清空/合并安装/导出合并 .TXT（`#btnMultiAll` / `#btnMultiNone` / `#btnMultiInstall` / `#btnMultiExport`）。
- `_app.js` 新增 `modeAddrMap` / `multiSelected` / `analyzeMulti` / `multiInfoHtml` / `renderMultiList` / `updateMulti`：逐地址合并，报「原始→合并条数、去重数、预计秒数、同址不同值明细、同槽占用组」。
- 冲突>0 或同槽重复时需二次点击「合并安装所选」才下发（明示后者覆盖前者）；零冲突时直接下发并提示可同时驻留。
- 导出功能生成 `S9_MULTI_<N>MODE.TXT`（`eq <va9> <qword>`），复用 `buildLines` 的合并结果。
- 离线等价 CLI：`tools/mls9txt.py build --merge k1,k2`（`merge_modes()`：按地址去重、后档覆盖前档、`hist` 记录覆盖链），输出 `S9_MERGE_<N>MODE_<md5前6位>.TXT` 并打印冲突统计；实测 `3kog_100p+3kog_100p_exp` 150→75 零冲突、`cs6k_25p+3kog_100p` 102 条零冲突、`2kog_60p+3kog_2880` 210→105 且 85 处同址冲突（与网页 S9 断言一致）。
- `_body.html` / `_style.css` / `index.html` 同步（内联 CSS + 内联脚本 90105B，node --check OK），`dist_s9_web.zip` 重打包。
- `_dom_smoke2.js` 扩到 15 项：S4 改为 15 档，新增 S7 多档列表渲染、S8 等价档零冲突、S9 同址冲突=85、S10 零冲突组合；`node _dom_smoke2.js` → 15 pass / 0 fail。

## 2026-12-09 · X422_4K_OG_50p 上激活器（网页 + 文件）

- `tools/mls9txt.py` `_mode_table()` 纳入 `mlmode_s9_422_exp.EXPERIMENTAL_MODES`，`build_mode("x422_4k_og_50p")` 可直接编译（23 行 / 690B）。
- `tools/webgen/_emit_payload.py` 新增 `EXTRA_422`（唯一真机 PASS 档）→ `dist_web/payload.js` g2 由 14 档增至 15 档（21 ops），全量 18 个模块仍与 mls9txt 输出逐字节一致。
- `dist_web/_app.js` MODE_SPEC 增 `x422_4k_og_50p` 行，`index.html` 内联已同步（node --check OK），`dist_s9_web.zip` 同步更新。
- `archive/sd_activation/dist_txt_card/S9_X422_4K_OG_50P.TXT` 重新生成（690B）。

## 2026-12-09 · 4:2:2 首个 PASS 归档 + NTSC 3K 高帧判死 + 三段台账

- 新增 PASS：`X422_4K_OG_50p`（4K Open Gate 变形宽银幕 H.264 10-bit 4:2:2，3840×2160 @50p，yuv422p10le，199.5 Mbps，证据 P1057915.MOV）→ 能力表 15 档 / 14 真机 PASS。
- NTSC 3K 120p 判死：E2/E3/E5/E11 四档（2880×1920 与 2880×1600 @119.88p，合成/原厂/1-col/2-col）分别冻死、花屏、花屏、看门狗复位；结论 119.88p 高度上限 = 半高驱动 drv=0x17 的 1176 行，写入 closed_tracks。
- 新增工具：mlmode_s9_422_exp.py status（PATCHED/STOCK/OTHER 实读）、tools/gen_experiment_log.py（自动生成文档）。
- 新增文档：docs/23_实验记录_成功·失败·挂起.md（成功 14 档 / 失败 15 条负向边界 + 3 条关闭轨道 / 挂起候选池）+ 二次开发硬约束 5 条。
- 表格同步：data/LUMIX_S9_关键能力总表.xlsx、README.md、tools/README.md、experimental_hfr_120p_untested/README_HFR_120P_UNTESTED.md。

**现象**：相机已经通过 `RAM 9340=1` 进入 CDC 串口模式（设备管理器显示 `04DA:FFFE`），
此时再点第 1 步的「连接并只读校验」，浏览器弹「找不到兼容设备」。

**原因**：`usbOpen()` 的 `requestDevice` 过滤器只写了 `04DA:2370`。设备一旦变成 `04DA:FFFE`，
WebUSB 的过滤器就匹配不上，Chrome 直接把弹窗内容过滤成空，报 `NotFoundError`。
就算勉强选到 `FFFE`，`hasVendorIf` 也找不到 FF/A0/B0 接口（那是 CDС 数据接口，class `0x0A`），
仍然走不通。

**修法（`dist_web/_app.js`）**

- 新增 `USB_PID_CDC = 0xFFFE`；`usbPickGranted(want)` 在已授权设备里按「服务模式优先、串口模式兜底」挑选。
- `usbOpen()`：`requestDevice` 过滤器同时列 `2370` 与 `FFFE`，一次弹窗就能选中相机；
  选到 `FFFE` 时抛带 `cdcDevice` 的错，而不是笼统失败。`NotFoundError` 换成可执行的中文提示。
- `btnUsbProbe` 的 catch 识别 `cdcDevice`：识别到设备 → 提示「已处于 CDC 串口模式（04DA:FFFE），
  没有厂商接口读寄存器，这不用修，直接去第 2 步连串口」；弹窗被取消 → 明确说「没有勾选相机」。
- `cdcFindEps()` 两轮扫描：先认 `FF/A0/B0` 的 bulk 对，找不到再退化成「任意一进一出 bulk」，
  兼容真·CDC 模式的 `CDC-DATA`（class `0x0A`）接口，不再误报「没有可用的 CDC bulk 端点」。
- `serialPick()` 在多个已授权串口里优先挑 `04DA:FFFE`，避免连到电脑上别的 USB 串口设备。
- `makeUsbCdcTransport().open()` 在拿到 CDC 设备时正确取接口号（原实现在非 `0xFF` 类接口上会 `undefined.interfaceNumber`）。

`dist_web/index.html` 重新内联（63881 字节），`dist_s9_web.zip` 同步；`docs/08` 补充 `FFFE` 情形说明。

---

## [v1.7.1] - 2026-12-08

### 新增
- `tools/mls9upd.py`：官方 `.UPD` 准备与核验（只读，不刷写）。
  - `fetch`：官网支持页取包路径、Referer ACL 403 坑、已知原包 md5/sha256。
  - `verify`：magic / 机型 MC8259 / 版本 BCD(u16@0x1C) / encMode / payload 区间 /
    头部 CRC / ECDSA 段 / 55 分区统计（blocks 以 64KiB 计）/ 大小与哈希命中已知原包。
  - `inspect`：列出 updater 会写的分区，说明 program / compress_pr 覆盖载荷扇区，
    即 G5「官方包能否覆盖载荷态」的前置条件。

### 修复
- `verify` 的 BCD 由 u32@0x1C 改为 u16@0x1C（原读出 0x2100210）。
- 分区合计由未乘 64KiB 的裸 blocks 改为字节数，并与 payload 长度对照。
## 2026-12-08 · 下架 2.4K Open Gate（存在恶性 bug）

**下架**：`24k_og_100p`（S11 / 2.4K Open Gate 2400×1600 @ 100.00p）从稳定路径整体移除。
该档在真机上表现异常（录像/取景不稳定），不符合「稳定优先」标准，故不再作为可下发档位。

**影响面（全部已同步）**
- `tools/mlmode_s9.py`：`MODES` 由 15 档降为 14 档，删除 `24k_og_100p` 条目，原位留注释说明下架原因。
- `dist_web/_app.js`：`MODE_SPEC` 同步删除，第 3 步下拉只剩 14 档。
- `dist_web/payload.js`：重新生成，`mods=14`，`total 1618 ops / json 46193 B / b64 8384 B`，17 个模块与 `mls9txt` 逐字节一致。
- `dist_web/index.html`：文案 15 档 → 14 档（标题/副标题/小节标题/说明/两处注释），重新内联并同步进 `dist_s9_web.zip`。
- `data/verified_modes_manifest.json`、`data/patch_inventory.json`：S11 条目保留（历史实测数据有效）并加 `withdrawn: true` 标注。
- `README.md`：档位表中标注「已下架（恶性 bug）」，历史验证数据原样保留。

**未受影响**：2.4K 的离线 422 试验分支 `x422_24k_og_100p` 仍在 `experimental_422_untested/`，与稳定路径隔离。

---

## [v1.7.0] - 2026-12-08

### 新增 — G5 闭环测试工具链（载荷态可逆性验证）

- `tools/mls9keep.py` 新增 6 个子命令：`p1` / `p2` / `g5` / `stage` / `sectors` / `backup`。
- `p1`：探针链（5 条幂等 `eq` 行写原厂现值），验证 `install-2..6 → eMMC → 解压 → RAM → glue → stub → read_file` 全通路，零副作用。
- `p2`：真链（boot 段重放 `S9KEEP.DAT` 604 条记录 + 业务 stub），卡上需 `S9KEEP.DAT` + `S9PROBE.TXT`。
- `g5`：打印 6 条可逆性判定（官方 `.UPD` 是否被接受 / 刷完能否进 UI / `0x2CC0000` 头两个 u32 / `0x308DC00` 的 bl 目标 / 拔卡后补丁是否失效）。
- `sectors`：7 个回滚扇区清单与 stock / 载荷态期望值。
- `backup`：生成 `dist_g5/rollback/sector_plan.txt`（`emmc_read/write` 的 ARM64 桩计划）。
- 新增 `docs/15_G5闭环测试_装载荷拔卡刷官方UPD.md`（221 行）：三阶段产物、安装步骤、六条判定表、三层回滚、7 条风险提示、最短路径。

### 修复

- `_chain_tables()` 的 FNV 链语义：`install-(i+1)` 写的是第 `i-1` 个表槽，因此 BEFORE = slot `0..i-2` 已写、AFTER = slot `0..i-1` 已写。原来的 `j < i` / `j <= i` 差一位，会让 `install-3` 起全部失配（真机表现为写前中止，不变砖但白跑）。
- `install-1` 的 `TAB_B` 改为全零（原写入 `fnv(chunk0)`）。vendor 语义：`install-1` 只写 `0x3ABB200`（不在表槽范围），是桥接步，不参与校验。
- `build_installers_chain()` 里 `PAYLOAD_DIR` 未加 `E.` 前缀导致 `NameError`。
- `INSTALL6_CAP_BYTES` 的注释把 `0x3ABB400 - 0x800 - 0xDFAB9E - 98` 误算成 `0x2CBCBC2`（实为 `0x2CC0000`）。

### 验证

- `python -X utf8 tools/mls9keep.py selftest` → **7 段全 PASS**（新增第 7 段 `_selftest_chain_tables()`：probe 与 snapshot 两条链的 BEFORE/AFTER/IMG 三项逐条比对）。
- `python -X utf8 tools/mls9keep.py verify` → 604 records, 0 mismatch, 4848 bytes。
- `python -X utf8 tools/mls9keep.py p1/p2` → `dist_g5/` 14 个文件，install-6 各 14661376B。

### 文档

- 新增 `docs/15_G5闭环测试_装载荷拔卡刷官方UPD.md`：三阶段产物、探针原理、安装步骤、六条判定表、三层回滚、七条风险提示、最短路径。
- `docs/14` 第 6.1 节改写：`mls9txt.py push/run` 已归档，改指 `s9direct.py` + `mls9keep.py verify`；新增 6.1b 指向 docs/15 的 G5 门。
- `docs/07` 第六节补「装了 eMMC 载荷之后的五层恢复」（拔卡 / 空快照 / 官方 .UPD / 串口回写 / 拆机）。
- `tools/README.md` 的 `mls9keep.py` 行补全 G5 六个子命令。

---

## [v1.6.0] - 2026-12-08

### 新增：长效保持（待机自刷新 + boot 阶段快照回放）

* 新增 `tools/mls9keep.py`：把已验通的补丁集固化成 `A:\S9KEEP.DAT` 快照，
  并生成 boot 阶段"读卡 → 校验 → 写 DRAM → 刷 I-cache"的 ARM64 载荷（418B）。
  承载在 `tools/mls9emmcd.py` 已验通的 7 步 eMMC 链上，**不新增任何 eMMC 业务写入面**。
* 新增 `docs/14_长效保持_待机自刷新与boot回放.md`：机制证据（DDR retention 三模式 +
  S5II 活体 A/B 零差异）、三层结构、快照格式、三种装法、六道验证门、变砖边界。
* 核心结论：相机正常电源开关 = suspend-to-RAM（DRAM self-refresh），RAM 补丁天然活到
  下次开机；缺的只是冷启动后自动回放这一环 —— 由 boot glue 补齐。

### 修复（`mls9keep.py` 编码器，均已落盘并加永久回归门）

* `movz` / `movk` 基址错（sf=0 时 imm16 错位、movk 无条件 +0x80000000）。
* `mul_reg` 实为 MADD（缺 Ra→Ra=x0，累加污染）→ 新增 `mul32`（0x1B007C00）。
* `add_reg` 只有 32 位 → 新增 `add64`（0x8B000000）。
* FNV 素数寄存器未初始化（mul 恒 0）、magic 常量缺高 16 位、EEPROM 护栏判据写反。
* boot 段未保存 `x29/x30` → `bl read_file` 覆盖 LR 导致段内无限自循环。
* boot 段污染 callee-saved `x19`（glue 的 record 指针）/ `x20`（`'S9RP'` 常量）。
* imgs 布局冲突：boot 段与 stub 重叠 → `K_BOOT` 移到 900（RAM 0x11E5AA653）。
* chain glue 落点必须复用 vendor glue 槽（RAM 0x11E5AA900，install-7 的 bl 目标）。
* install-6 EXT 链 FF 长度 99 → 98。

### 验证

* `mls9keep.py selftest` **6 段全 PASS**（含新增第 6 段：glue→boot→stub 端到端，
  断言 record 四字 + 两条补丁落盘 + 最终 pc=0x11CA58C10）。
* `mls9keep.py verify`：604 records, 0 mismatch, 4848 bytes。
* `mls9keep.py build`：dist_keep/ 5 文件 + emmc/ 5 文件。

# Changelog

## [v1.5.0] - 2026-12-08
### Added
- tools/mls9emmcd.py：eMMC 持久化载荷生成器（探索性，未上真机）——stub 552B / glue 124B 自研，imgs 2048B 布局（stub@k305→0x11E5AA400、glue@k1585→0x11E5AA900），install-2..5 镜像+FNV 链重算，selftest 4 段含 unicorn 端到端仿真全 PASS；dist_emmc/ 产物；docs/10_eMMC持久化载荷与风险门.md。

## [v1.5.0] - 2026-12-08

### 新增纯 Web 端激活器 + 本地启动器（照 wlxz-v 方法路径）

- **`dist_web/`**：`index.html`（单文件，无 CDN）+ `payload.js`（schema 10，1693 条写操作，9.3 KB）。
- **第 1 步 WebUSB**：`04DA:2370` 只读校验机型 `DSCD641` → 写 RAM `9340=1` → 回读逐字节确认存档未被改动（与 `mlservice.py enable-console` 同语义）。
- **第 2 步 WebSerial**：115200-8N1，按 python 固定写序注入 ProRes 派发器（53 条），支持热切换 level、状态回读、双向无损卸载。
- **第 3 步**：原生菜单日常包（316 条）与 15 档自定义模式（27–147 条/档）。
- **`启动网页激活器.bat`**：探测 Python → 起 `127.0.0.1:8731` → 轮询端口就绪 → 开 Chrome/Edge → 关窗停服务 + `taskkill` 收尾。
- **`tools/webgen/_emit_payload.py`**：载荷生成器，构建期把 JS 序列化结果还原成 `eq`/`ed` 行与 python 参考逐行比对。
- 校验结果：daily 316 条 diffs=0；15 档 15/15 TOTAL DIFF 0；ProRes 53 条 diffs=0；18 个模块 1640 ops 全一致。
- **`docs/08_Web端与本地启动器.md`**：四步操作、15 档表、浏览器支持矩阵、卡加载半成品结论。

## [v1.4.1] - 2026-12-08

### 新增「拍什么档 → 机内画质选哪条」模式对照表

- **README 新增模式对照表**（紧跟色度采样硬约束之后）：左列「实际拍出什么」、右列「相机以为在拍什么」，覆盖 14 个已验证档 + 试验档。例：要拍 3K Open Gate 100p（`S12_3kog_100p`）→ 机内选 **MOV · FHD 100.00p (0x00FB) 10-bit HEVC 4:2:0 150M + PAL + 关 E-防抖**。
- **docs/03 新增 §6 对照表**（精简版），与 README 同口径。
- **mlmood.py list 头部新增两行速记**：一行给「机内画质对照」速查，一行指向完整表位置。
- **口径说明**：相机永远以为自己在拍最普通的那档——挂靠条目决定编码器管线与时序；这正是自定义分辨率能生效、也必须严格按表选画质的原因。

## [v1.4.0] - 2026-12-08

### 新增「探索版 · 未实测」4:2:2 试验分支（独立目录，不影响已验证链路）

- **新增目录** `experimental_422_untested/`：存放 H.264 10-bit 4:2:2 编码路径的试验补丁，与 `tools/` 并列、互不影响，可整目录删除。
- **新增引擎** `tools/mlmode_s9_422_exp.py`（副本 `experimental_422_untested/tools/mode422.py`）：复用已验证前 5 层（传感器 LUT / ISP 裁切 / P06 几何 MOVZ / P09 VCL / Live View），Layer 4 换成 H.264 4:2:2 的 `DESC` 单切片几何写入（含 `+0x44` stride），并剥离 HEVC TILE 表族。
- **10 个试验档**：`x422_cs4k_25p` / `x422_cs4k_240` / `x422_cs4k_83` / `x422_3kog_2880` / `x422_3kog_2976` / `x422_2kog_60p` / `x422_2kog_120p` / `x422_3k_cs_120p` / `x422_24k_og_100p` / `x422_3kog_100p`；离线编译 85–157 qword 全部通过，均可用 `--dry-run` 查看逐条 qword。
- **真机安装需 `--force`**：不加只打印警告并以退出码 2 结束，防止误装。
- **README 顶部新增「试验版内容警示」**：明确区分 14 个已验证档与 10 个 `x422_*` 试验档，列出 10 类预期异常（冻帧 / 锁死 / 1–3 秒停录 / 绿边 / 无索引 / 卡速 / 菜单缺失 / 重启循环 / LV 黑屏 / 过热）与万能复原口径（扣电池 5 秒）。
- **与已验证链路隔离**：试验档不进 `mlmood.py list` 的 14 档清单，不参与 `preflight`。

## [v1.3.0] - 2026-12-08

### SD 卡载荷方案重写：二进制容器 → 文本脚本（真机验证通过）

- **推翻 v1.2.x 的 S9C1 二进制容器方案**。真机 `script A:\S9AUTO.BIN` 输出 `'S9C1\x80\x04' is invalid command.` 等 6 段报错，证实 **`script` 是行导向文本解释器，不是二进制加载器**——1236 B 的 ARM64 载荷被按行切碎逐段查命令表。原判断「fw21-loader 未安装是根因」也不成立：装好引导桩同样救不了，格式本身错了。
- **新方案**：一个模块 = 一个纯文本 `.TXT`，每行一条 shell 命令（`eq`/`ed`/`echo`）。已验证 `echo MOOD-TEST-BEGIN / eq 11e5b4000 0011223344556677 / dq 11e5b4000 / echo MOOD-TEST-END` 在真机写入并回读正确。
- **新工具 `tools/mls9txt.py`**（约 470 行，取代 `mls9c1.py`）：`build --preset daily|menu|base --mode <key> --all` / `verify` / `list` / `push --files` / `run --file --wait --check`。`push` 走 XMODEM，`run` 触发后静置再核对。
- **产物 `dist_txt_card/`**：`S9_0B.TXT` 8 行 208 B、`S9_MENU.TXT` 285 行 8511 B、`S9_NR0.TXT` 30 行 644 B、`S9AUTO.TXT` 325 行 9397 B（合并版）。
- **真机全量验证通过**：`push` 9397 B -> OK；`run --wait 80` 后 `mlunlock_s9 status` 显示 10 站点全 PATCHED（8 条补丁 + 2 条 reclim 正确保持 STOCK），NR0 四站点抽查命中，菜单表与双指针独立核对一致；`verify` 328 commands 0 BAD。
- **实测到的三条硬约束**（已写进工具）：`wait` 在脚本解释器里被跳过；`script` 嵌套是异步的（0.6s 返回但子脚本仍在跑）→ 必须 `build_merged` 合并成单文件；对未映射地址 `eq` 会崩 shell 线程并丢失脚本剩余全部行 → `check_writable()` 在生成阶段拦截。
- **shell 行为台账**：写入约 **151 ms/条（6.6 条/秒）**；路径必须 `A:\` + 反斜杠（`A:/` 报 cannot open）；`ls` 在该 shell 里恒报 `cannot access`，不能用它判断文件存在。
- **文档**：`docs/06_SD卡载荷使用手册.md` 全量重写（202 行，10 节）为文本脚本方案版；`docs/03` 增加「免串口方案」小节；`docs/04` 增加 SD 卡方案的写入区间表；`docs/05` 修掉遗留的 S9C1 引用。

## [v1.2.1] - 2026-12-08

### 色度采样硬约束标注（4:2:0 专用 / 4:2:2 例外）

- **README 新增「色度采样硬约束」表**：`S2`-`S13` 十二档自定义几何/帧率**只能**选 `10-bit HEVC 4:2:0`（补丁只重写 `DESC`/`TILE` 的 4:2:0 行）；`S0b_native_menu` 的 ProRes 422/HQ 与 200–800M All-Intra **只有 4:2:2**（原厂表内无 4:2:0 ProRes 条目）；`S1_nr0_full` 与采样无关（实测载体即 `h264 / yuv422p10le` 150M）。
- **docs/03 新增「5. 色度采样硬约束」逐档表**（该选哪条质量条目 / 绝对不要选什么 / 误选现象 / 复原），并在「故障排查」表补一行 `S2`-`S13` 误选 4:2:2 → 取景冻死、按录即锁、黑屏。
- **docs/04 §四 加范围提示**：`UHD4K_48_50_60P_DESCS` / `FHD_HFR_DESCS` / `OG6K_24_25_30P_DESCS` 只改 4:2:0 行，4:2:2 行保持原厂字节。
- **manifest 升 v1.2.1**：新增 `chroma_sampling_policy`（`hevc420_only_stages` 12 档 / `chroma_is_422_stages` / `chroma_irrelevant_stages` / `wrong_pick_symptom` / `recovery` / `verify_cmd` / `expected_pix_fmt=yuv420p10le`）。
- **新增工具**：`tools/analysis/doc_chroma_v121.py`（幂等注入器，二次运行 0 重复）。

## [v1.2.0] - 2026-12-08

### 项目更名与 Plan B 档位注册

- **项目更名**：`lumix-s9-mood` -> `lumix-s9-mod`（目录改名 + 文档/脚本内 13 处引用同步；`mlmood.py preflight` 复验仍 **4/4 PASS**）。
- **新增档位**：`S13_2kog_60p`（2K Open Gate `1920×1280` @48/50/60p，UHD 路径 2×2 12-bit `drv=0x08`），已注册进总控，可直接 `mlmood.py install S13_2kog_60p --port COM3`；离线编译 **110 qword**（102 固件 + 8 Scratch），与 `S6`/`S7` 同构。
- **状态口径**：真机 PASS 仍为 **13 档**；`S13_2kog_60p` 记为待实拍，`data/verified_modes_manifest.json` 升 v1.2.0 并新增 `pending_verification_stages`。

## [v1.1.0] - 2026-12-08

### Track E：全画幅 HFR 100/120p 五档落地（推翻 v1.0.0「物理不可行」结论）

- **新增五个通过档位**：`S8_2kog_120p`（1920×1280）、`S9_3k_cs_120p`（2880×1152）、`S10_3k_us_120p`（2880×960）、`S11_24k_og_100p`（2400×1600）、`S12_3kog_100p`（2880×1920，553 MP/s）。
- **根因复盘**：v1.0.0 判定的「FHD HFR 感光窗口锁死 16:9 / 1080 行」不是物理上限，而是补丁缺口：缺 PAL 100p LUT `slot 50`（`0x11E3CDA28`，原厂 `0x18`）、`calc_crop` 只改部分点位、`drv=0x09` 未写自定义时序（`hmax=448 / vmax=2142 / ws5=60`）。
- **量化验收**：五档同机位对原厂 6K `P1057891` 配对互比，`k=sx/sy` 全部 `1.0000`；100 帧唯一性 0 复制帧（`P1057884` 的 3 对静帧为高光边缘，非插帧）；接触印相位于 `evidence/2026-12-08_hfr_verify.jpg`。
- **新增工具**：`tools/analysis/hfr_verify.py`（成片一键验收）与 `tools/analysis/doc_sync_v110.py`（文档同步器，幂等）。
- **文档同步**：README / docs/01-docs/05 / tools/README 全量升到 13 档 / 5 方向，docs/05 第二节改写为「已推翻 + 根因 + 现存边界」。
- **排除项**：`P1057883` / `P1057887` / `P1057888` / `P1057889` / `P1057890` 为旧时序中间态片段，永久不入 PASS 证据集。

## [v1.0.0] - 2026-12-08

### 归档里程碑：2026-12-07 ~ 2026-12-08 真机集中验收通过项全量归档

- **Track A · 原生机内菜单解锁 (`S0b_native_menu` / `mlunlock_s9.py`)**
  - 利用 DC-S9 单一 12B 步长总菜单表 `0x10FA00FB0`（内置 42 档 ProRes 422/HQ），将 142 条原厂行 + 43 条 200–800M 10-bit 4:2:2 All-Intra 扩展至 `0x11E5B4000`（2,240 B），并同步解锁 8 处固件点位（含 P09 Preset4 Bank-7 `0x11F0ED7FC`）。
  - 真机实测通过：菜单正常出现、试录与回放正常；`P1057845`/`P1057846` 实测 **ProRes 4096×2160 @25p `yuv422p10le` 818.0 Mbps**。
- **Track B · 真 0% NR & 0% 锐化全链路 v2 (`S1_nr0_full` / `mlnr0_v2.py`)**
  - 修复旧版漏写 `3DNR_AlphaSel_1 (ALPHASEL=1)` 导致 `ALPHAVAL=0x00FFFFFF` 被硬件忽略的问题，补齐 `pq_3dnr` 权重钳位、`IM_3DNR_Set_Spnr`、R2Y 双路径（tuning + setup）锐化与色度抑制，共 28 条 4 字节指令 / 11 个 ISP 阶段。
  - 同机位受控 A/B 实测通过（`P1057853` vs `P1057854`，scene diff=3.35，1056 块配对）：时间域噪声中位 `1.276×`、p90 `1.680×`；梯度锐度 `0.914×`、Laplacian p99 `0.812×`。
- **Track C · 全画幅宽银幕 CinemaScope & XPan (`S2–S5` / `mlmode_s9.py`)**
  - 补齐 B25 APS-C C4K 硬编码裁切绕过（`0x11CBE9EFC/904`）、全 6 处 P06 几何点、P09 Venus VCL 尺寸分派开关（`0x11EE172AC..42C`）与 2-col/1-col 平衡 CTU 行表，新增串口断线自动重连重试机制（最多 6 次）。
  - 真机 `ffprobe` 实测通过：
    - `S2_cs6k_25p` (`P1057855`): `5952×2512 @25p` (2.3699:1, 198.9 Mbps)
    - `S3_cs4k_25p` (`P1057856`): `4096×1728 @25p` (2.3704:1, 151.8 Mbps，彻底解开历史停录卡死)
    - `S4_cs4k_240` (`P1057857`): `4096×1728 @50p` (2.3704:1, 196.9 Mbps, 354 MP/s)
    - `S5_cs4k_83` (`P1057858`): `4096×1536 @50p` (2.6667 = 8:3, 196.4 Mbps)
- **Track D · 全画幅 3K Open Gate 48/50/60p (`S6–S7` / `mlmode_s9.py`)**
  - 主传感器 LUT `0x11E3CD960` 槽位 `[33..36, 85..88]` 切至 `drv=0x08`（`3052×2034` 12-bit 2×2 Binning 全幅读出）+ 平衡 CTU 行表。
  - 真机 `ffprobe` + 锁机位 FOV 实测通过：
    - `S6_3kog_2880` (`P1057860`): `2880×1920 @50p` (3:2, 196.3 Mbps)
    - `S7_3kog_2976` (`P1057866` vs `P1057865` 原厂 6K): `2976×1984 @50p` (197.1 Mbps)，**FOV `k=1.010`、匹配分 `0.981`、偏移 `(-0.2%, -0.2%)`**，实证真全幅方形像素 3:2（对照原厂 4K50p 实测 `k=1.490` APS-C 裁切）。
- **新增项目设施**
  - 新增统一总控 `tools/mlmood.py`（仅收录 PASS 档位，默认 `--no-lv` 安全开关）与公共固件定位器 `tools/fw_locate.py`。
  - 归档 6 个本日编写并使用的量化验收脚本至 `tools/analysis/`。
  - 编写完整技术文档（`docs/01..05`）、机器可读台账（`data/*.json`）与纠偏后的实测记录（`evidence/`）。

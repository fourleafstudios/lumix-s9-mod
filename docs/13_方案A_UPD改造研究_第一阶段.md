# 13 · 方案A（改官方 UPD + 原厂刷写）研究 · 第一阶段

> 目标：验证 Luminol 式「改官方固件包 + 纯 RAM 解锁放过 ECDSA + 让相机原厂 updater 写盘」在 DC-S9（MC8259 / FW0210）上是否可行，并把研究推到可操作阶段。
> 素材：D:/DSH/work/magiclumix/20_固件数据_FIRMWARE/ 下已解出的全部 55 个分区镜像；tools/mls9emmcd.py（现有 raw-write 方案对照）。

---

## 0. 一句话结论（本阶段）
**S9 完全具备 Luminol 需要的三个前置条件中的两个半**：① 存在「原厂裸存 + 会执行 + 内嵌 updater + 内嵌 P-256/ECDSA + 有超大 0xFF 空穴」的分区（= P05 program，已全部证实）；② 各分区镜像的加载基址已用权威补丁值逐条证实。**唯一未闭环的是第三点——「运行期放过 ECDSA 的 RAM 开关/补丁点」尚未定位**。这是方案A能否成立的唯一命门，已定位到 ECDSA 代码与 updater 校验簇，下一步做定向逆向即可收敛。

## 1. 基线事实（全部实证，非推测）

### 1.1 三类分区镜像的加载基址已用权威 stock 值逐条证实
用 data/patch_inventory.json 里已知的补丁站点 stock 值（这些是之前真机验证过的地址）反查镜像，全部命中：

| 镜像 | 基址 | 大小 | 存储形态 | 证据（stock 逐值命中） |
|---|---|---|---|---|
| 分区05_主程序_program | **0x10F925E00** | 46,923,776 (0x2CC0000) | **裸存（不压缩）** | prores_fmt_slot@0x10F9FEF20 = 0x000000000004000B ✓ |
| 分区06_压缩主程序 compress_pr（解压后） | **0x11C336000** | 36,127,440 (0x22742D0) | LZ4 压缩存储，运行时解压 | S1_nr0_full 前 10 站点 10/10 ✓；S0b 4 条 ✓ |
| 分区09_postboot3 | **0x11ECF6000** | 8,257,536 | 裸存 | prores_bank7_4k@0x11F0ED7F8 = 0x1a80002152a81801 ✓ |

→ 这意味着：**P05 是裸的、会被执行的程序分区**（正是 Luminol 的 `[3]program` 同构目标）；P06 是压缩的协处理器/DSP 主程序（要改必须重压缩，麻烦且改压缩流长会动容器头）；P09 是另一块裸程序。

### 1.2 分区05_program 的结构（本阶段首次完整摸清）
- 文件头 0..~0x1000 是一张**段/区域描述表**（16 字节/条：地址、类型=4、大小字段…；首 u32=0x0f926000）。
- 从 0x1000 起是裸 ARM64 代码与数据；含 "vc04v-MC8259-1ST-r"（平台标识）、"Kernel Version 1"。
- **含完整的原厂更新引擎**：字符串族 `KIZ_STUPDATE_MODE` / `KIZ_STUPDATE_CORIN…`（多处）、"Verifying Checksum ."、"updating bi…"、"status update"、"Bad magic num"。
- **含 P-256/ECDSA 密码学实现**：曲线常数表 b/Gx/Gy 连续坐落于文件 0x13b67ab / 0x13b67cb / 0x13b67eb；另有一处用 movz/movk 立即数内联展开曲线参数（文件 0x12b96e0..0x12b9750+，VA 0x110BDF4E0+），是 ECDSA 验签的核心运算候选。还有 "ECDSA" 字串@文件 0x111f97e、"pubkey1"@0x1aa70be、"RSA-AES128-GCM-SHA25…"@0x8fb41b。
- **尾部有一个 16 MB 的纯 0xFF 空穴**：文件 0x1D28C00..0x2CC0000，对应 **VA 0x11164EA00 .. 0x1125E5E00，共 16,348,160 字节**。这是放 loader 的天然位置（远超 Luminol 的 1KB 需求）。

### 1.3 更新包校验逻辑的关键位点（VA，基址 0x10F925E00 之上）
- **更新包魔数 = 0x56190527**（在 0x10FAE9240 / 0x10FAFA274 / 0x10FAE9474 三处被比对：`mov w0,#0x527; movk w0,#0x5619,lsl16`）。
- **签名/容器结构解析函数 @0x10FAE9440**：校验 magic=0x56190527 → 校验 byte[0x1e]==6（签名类型）→ 读长度@0x40（rev 大端）→ 逐字扫描 → 尾调 0x10FAFAF9C。
- **单组件校验编排 @0x10FAE91F8**：magic → `bl 0x10FAF9D6C`（比对存储哈希@[x19+4]）→ `bl 0x10FAFA078` → `bl 0x10FAF9DBC`（比对@[x19+0x18]），任一失败打诊断串并返回错误。
- **组件列表分派 @0x10FAE90C4**：按 w2 计数遍历组件指针数组，查类型位图（`0x400<<type`）与名称表 0x10FB260E0。
- 以上是**逐组件的 CRC/SHA 校验**；**整包级 ECDSA 验签的入口尚未钉到**（见第 3 节）。

## 2. 与 Luminol 的对照（本阶段更新）
| 条件 | Luminol(S5) | S9 现状 | 状态 |
|---|---|---|---|
| 裸存+会执行的分区 | [3]program | **P05_program 裸存、基址证实、含 updater** | ✅ 满足 |
| 分区内有 0xFF 空穴放 loader | program 内 1KB 空穴 | **P05 尾 16MB 空穴（VA 0x11164EA00..）** | ✅ 满足（更宽裕） |
| updater 与 ECDSA 在同一可达分区 | 是 | **是（P05 内既有 updater 又有 P-256）** | ✅ 满足 |
| 运行期放过 ECDSA 的 RAM 开关/补丁 | RAM 0x8631801A=1 | **未定位**（已到 ECDSA 代码+校验簇） | ❌ 命门·待逆向 |
| 可恢复（版本号 trick / 盲刷通道） | 版本号 + 通道4 | 待定位版本号存址 / 盲刷组合键 | ⏳ 待查 |
| 重新打包 UPD（重算 SHA256+CRC32） | 有工具链 | UPD 工具链在 30_UPD解包器_UPD_TOOLKIT（.mjs，仅解包/部分打包，需核验写回能力） | ⏳ 待核验 |

## 3. 下一阶段定向逆向计划（把「命门」钉死）
按优先级：
1. **钉整包 ECDSA 验签入口**：从内联 P-256 常数的运算函数（VA 0x110BDF4E0 附近）向上找调用者（`bl` 目标落在该函数），再向上到「读 UPD 尾部签名 → 调验签 → 得 accept/reject」的编排函数。目标：找到那个 `if(verify==ok) proceed; else reject;` 分支。
2. **找放过开关**：反查该分支依赖的全局变量/结构位。对标 S5 的 `0x8631801A`——很可能是一个 RAM 里的「跳过验签」标志或「当前是服务/工厂模式」标志。确认它可被服务模式（04DA:2370 + `9340` 式寄存器写 / selector 写）置位。
3. **确认 P05 尾部 16MB 空穴在运行期确被映射**：查 P05 分区是整片 XIP/整片拷贝进 RAM，还是按段加载——决定 loader 放尾部 VA 是否可达。若只加载前段，则空穴要挪到已加载段内的 0xFF 区（P05 内还有 0x1C1350 处 1712B 的 FF 小空穴可用）。
4. **核验 UPD 重打包链路**：确认 lumix-upd-toolkit 能否在「改分区内容后重算每分区 SHA-256 + 外层 CRC32 并写回合法 UPD」。若不能，需自写 packer（5 轮 AES-128-CBC，key=1d7a4492d9c785ea27a4b1302b86fc12；55 分区 92B 目录@0x2EC；payload@0x1800）。
5. **定位版本号存址（可逆性 trick）与盲刷通道**：S5 是 program@0x063B0000/02；S9 需在 P05 内定位机身显示版本号字段；盲刷组合键需真机试探（风险）。

## 4. 风险与边界（沿用 docs/10/11，本方案额外点）
- 方案A 相比现有 mls9emmcd raw-write 的最大收益：**把 eMMC 扇区写入交给原厂 updater**（带断电保护、Phase/校准保活），R1/R2/R3/R11 大幅转嫁。
- 但方案A 的新增风险集中在「**改包后 ECDSA 不通则原厂 updater 直接拒收**」——这其实比 raw-write 更安全（拒收=不写=不变砖），前提是绕过只发生在 RAM 且不动 eMMC 引导链。
- 仍存在：若为让原厂接受而永久改 eMMC 内的验签代码，则等同改固件（不可逆性质回到 raw-write）；**优先坚持「RAM 开关放过、eMMC 只写数据/loader」的 Luminol 姿态**。

## 5. 本阶段已确认可用锚点（写 loader / 后续用）
- P05 基址 0x10F925E00；FF 空穴 VA 0x11164EA00..0x1125E5E00。
- 更新包 magic 0x56190527；签名解析 0x10FAE9440；校验编排 0x10FAE91F8；组件分派 0x10FAE90C4。
- P-256 常数表（文件偏移）0x13B67AB(b)/0x13B67CB(Gx)/0x13B67EB(Gy)；内联曲线运算 VA 0x110BDF4E0+。
- UPD 容器参数：55 分区、92B/条目@0x2EC、payload@0x1800、5 轮 AES-128-CBC、key 1d7a4492d9c785ea27a4b1302b86fc12、外层 CRC32@0x040、ECDSA P-256@0x220。

---
**状态：研究进行中（第一阶段）。命门 = 运行期 ECDSA 放过开关，未定位但已缩小到 P05 updater 校验簇 + P-256 运算函数附近。**


---

## 第二阶段进展（定向逆向：ECDSA 定位与校验层拆解）

### 已确认的硬事实
- **P-256 常数在镜像中逐字节精确存在**：file 0x13B67AB = b `5ac635d8…27d2604b`、0x13B67CB = Gx `6b17d1f2…d898c296`、0x13B67EB = Gy `4fe342e2…37bf51f5` —— 标准 NIST P-256 常量，证明固件内含完整 P-256 实现。
- 另有"内联物化"副本：函数入口 file 0x12B7074 / **VA 0x110BD7074**，在 file 0x12B96E0 起用 movz/movk 把 Gx/Gy/b 拼进 x1..x13（点乘的常数装载）。crypto 库本体在此，函数很大。
- crypto 库的 6 个外部 BL 调用者：源 VA 0x110221DD0 / 0x1102243B8 / 0x11033317C / 0x11075A7F8 / 0x11080BC84 / 0x11087E468。其中 **0x110221DD0(file 0x8FBFD0) 紧邻 "RSA-AES128-GCM-SHA25…"@file 0x8FB41B** —— 这是 crypto 抽象/分发层（AES/GCM/SHA/ECDSA 的 wrapper）。
- **逐组件校验层已完整拆解（属 CRC/SHA 完整性，不是 ECDSA）**：
  - 编排器 **0x10FAE91F8(component*)**：先 chk_A(0x10FAFA270) 必须返回 1（仅当 component magic==0x56190527，否则走 0x10FB0DEA0）；再 chk_B(0x10FAF9D6C) 非零；再 chk_C(0x10FAF9DBC) 非零；返回 **0=通过 / 1=失败**（csel 累积）。
  - 组件容器解析 **0x10FAE9440**：同三道检查 + `byte[0x1e]==6`（签名类型）+ 读 `length@0x40`(rev 大端) 逐字扫到 0 → 尾调 0x10FAFAF9C（组件消费/拷贝）。
  - 分派器 **0x10FAE90C4**（调用者 0x10FAE93B4 / 0x10FAF05DC）。
- **更新模式/设置配置键字符串簇（候选"放行开关"）**：file 0x198871..0x19899D → VA 0x10FABE671 起连续：`KIZ_STUPDATE_MODE` / `KIZ_STUPDATE_CORING_C0/C1/C2/C3` / `KIZ_STUPDATE_SETTING`。"KIZ" 疑为 Kizashi 代号；STUPDATE=更新状态机，带 MODE/SETTING 键，很可能是"更新模式/校验级别"配置入口。

### 结构与难点
- crypto 函数头(0x110BD7074)、组件容器解析(0x10FAE9440) 的 BL 调用者都 = 0 —— 说明它们经**函数指针表 / 间接调用**分发，纯 BL 调用图上溯会断链；需要解析指针表（ADRP+LDR 到数据段函数指针数组，或 x18 平台寄存器基址结构体）才能继续上溯到"整包 ECDSA 验签 → accept/reject"。
- 逐组件层只做完整性（magic/长度/哈希）；真正**非对称 ECDSA 是整包级一次**，在 crypto 库，入口经指针表。

### 下一步（第二阶段续）
1. 解析指针表：在 crypto wrapper(0x110221DD0 附近) 与 0x10FAFxxxx 区找函数指针数组，还原"谁调 ECDSA_verify(hash, sig@UPD0x220, pubkey)"。
2. 捷径并行：逆向 KIZ_STUPDATE_SETTING/MODE 的读取者——若更新器有"工厂/开发模式跳过签名"的设置分支，可能比硬啃 P-256 更快；其值若存 RAM，走已有服务模式 RAM 写通道（tools/mlservice.py 的 9340 式写）即可置位。
3. 交付通道已就绪：服务模式 04DA:2370 + selector/寄存器 RAM 写（mlservice/mlusb 已有），找到地址即可写，无需新工具。

---

## 第二阶段·续：两路并行结果 + 战略判断

### 路径1（追 ECDSA 验签 accept/reject）——结构性受阻，且撞上强前证
- 校准过的 ADRP+ADD 全量 xref（9 万条 adrp 全扫）证实：逐组件校验函数（chk_A/B/C、orchestrator、dispatcher）都是**直接 bl** 调用（故不在 adrp 表里）；而 crypto 库本体 0x110BD7074 与组件容器解析 0x10FAE9440 既无 bl、也无 adrp 引用 → 经**间接跳转/函数指针**分发，静态调用图上溯断链。
- **关键前证（magiclumix 已有深度结论）**：
  - 01_手册_固件镜像_FIRMWARE.md §4：S9 FW0210 的 0x220 ECDSA P-256 覆盖整包，"改一个字节 updater 拒收"，"要可刷写 CFW 必须先解决 P-256 签名（私钥不可得），否则只能走 RAM 侧注入/内存补丁"。
  - 90_历史文档_LEGACY/历史_固件V21报告：解密后 SHA-256 42/42 自校验通过，签名边界 read-only。
  - 15_他山之石_FPSUP/lightbulb/s5ii_os/docs/boot/BOOT_HOOK_FINAL_REPORT.md（S5II，与 S9 同代平台）：.UPD 验签 "Exists and is strong"（CRC32 @0x200..EOF + ECDSA P-256 r‖s @+0x220 + AES-CTR 分区加密 + SHA-256 明文摘要 @+0x2C）；PERSIST_SETTING_FINAL_REPORT.md 明言 ".UPD is also ECDSA-P256 signed; there is no unsigned edit path."
  - **同报告关键正向发现**：BOOT_HOOK_FINAL_REPORT §"Boot-time authentication: None found" —— loader1 无 AES/SHA/ECDSA 指令或常数，只做范围校验；RTOS stage-1 无 SHA-256/AES/CRC 表。**即：boot/loader 路径无任何签名认证，只有 .UPD 更新路径有强 ECDSA。**
- **战略含义**：Luminol 成功的是**旧代 S5（MC801 V2.90）**，靠 RAM 开关 0x8631801A 关掉 .UPD 验签；**新代（S5II/S9）的 .UPD 路径是强 ECDSA、无已知 unsigned 路径，而 boot 路径无认证**。两代"软面"正好对调：旧代=UPD 可绕；新代=boot 无认证。→ **对 S9 而言，方案A（改 UPD + 原厂刷写）恰好撞在该代最强的那面墙上；而现有 eMMC boot-deposit raw-write（mls9emmcd.py）恰好顺着该代真正无认证的 boot 面 —— 技术站位其实是对的。**

### 路径2（找"跳过签名"的设置开关）——证伪：KIZ_STUPDATE 属图像引擎，非升级控制
- 定位到 50 字节/条 的字符串记录簇 @VA 0x10FABE63E..：HKIZ_STLINCYCL / HKIZ_STUPDATE_MODE / HKIZ_STKIZZ_ON / HKIZ_STUPDATE_CORING_C0..C3 / HKIZ_STUPDATE_SETTING / HKIZ_STFIXED_BLACK_C0。
- 但全 P05 **无任何 adrp 指向 0x10FABE000 页**、也无 8 字节绝对指针 → 这些键经更间接的注册表/偏移表访问（很可能在 EEPROM/设置库侧）。
- 命名证据（magiclumix 传感器模式报告佐证）："KIZ" = **vkiz = video Kizashi 图像处理引擎**（旁证 tg_vkiz_ctrl.c）；CORING=色彩 coring、STLINCYCL=style-in-cycle、FIXED_BLACK=固定黑电平 → **这是图像管路调参设置，不是固件升级校验开关**。此路作为"跳过签名开关"是误靶，已证伪。

### 结论与建议
- 方案A 在 S9 上大概率撞强 ECDSA（私钥不可得），期望值低；除非存在类似 S5 的"工厂/服务模式 RAM 跳过验签"标志（S5II 前证倾向"无"）。若要继续，唯一还有希望的探针 = 在 updater 状态机（0x10FADC000 / 0x10FADF000 / 0x10FAE1000-4000 簇，共 17-27 条 adrp 引用）里找"校验级别/更新模式"字段，看是否由服务模式寄存器（9340 类）置位。
- 更务实的站位：本代 boot 路径无签名认证 —— 这正是 mls9emmcd.py eMMC boot-deposit 能成立的根本原因。建议把精力转回**验证/加固 eMMC 路线**（真机单步 install-1 验证 + 断电保护门 + 版本锁定 dump），而不是在已确认强 ECDSA 的 UPD 面上硬碰。

---

## 第三阶段：更新模式后门探针 — 收尾（结论：未发现放行后门）
目标：在 updater 状态机/校验簇里找"校验级别 / 更新模式"字段，判断能否由服务模式（9340 类寄存器）置位来跳过 ECDSA。

结果：
1. **组件校验聚合器 0x10FAE92E8 反汇编**：对组件指针列表逐个 `memset(0x10) -> bl 0x10FAE91F8(verify) -> cmp w0,#0 -> csel 累积`，返回 0=全通过 / 1=任一失败。**纯完整性聚合，无任何 mode/config 条件分支可跳过**。
2. **校验簇 0x10FAE9000..0x10FAEB600 共 26 个函数**逐一列了 adrp 页与 bl 目标：全部落在 0x10FAFxxxx（本地校验/打印）与 0x10FB1xxxx（格式化/strcmp/memset），未见"按模式分派到不同校验强度"的分支。
3. **全 P05 关键字扫描**（SKIP / NOCHECK / IGNORE / FACTORY / DEVELOP / DEBUG / TESTMODE / SERVICE / UPDATE_MODE / UNSIGNED / UNLOCK / AUTHENT…）：**没有任何"跳过签名 / 工厂更新 / unsigned 放行"类字符串**。唯一沾边的 FACTORY_WIFI_TEST 是产测 WiFi；KIZ_* 是图像引擎；其余 Skip/Debug/Service/flash_unlock 全是 P05 内嵌 Linux 用户态（mtd-utils / pam / QCA9377 wifi 驱动）噪声。

附带发现：P05_program 内嵌了一整套 Linux 用户态（rootfs: /mnt/rfs2/usr/... 、mtd-utils、pam、QCA9377 wifi 驱动）—— program 分区其实打包了相机 OS。这是另一条潜在面（改 rootfs），但同样被整包 ECDSA 覆盖，不改变结论。

**结论**：「更新模式后门」探针 = **阴性**。结合 S5II 前证（no unsigned edit path）+ 组件校验层纯完整性 + ECDSA 走间接分发 → 判定 S9 的 .UPD 面没有可见放行后门，**方案 A 按"受阻"结案，不再投入**。

## 三阶段总结论
- 方案A（改 .UPD + 原厂刷写）在 S9 上受强 ECDSA 阻断，静态未找到任一放行开关/后门，期望值低，结案。
- 本代真正无签名认证的面是 **boot/loader 启动路径**（S5II 同代报告 Boot-time authentication: None found）。
- 因此 **eMMC boot-deposit（tools/mls9emmcd.py）是唯一对得上该代真实攻击面的免电脑路线**，技术站位正确。
- 下一步：转入 eMMC 路线的**真机安全验证流程设计**（先单步只写 install-1 验证 FNV 链 → 断电保护门 → 版本锁定 dump 核对），把不可逆风险压到最低。

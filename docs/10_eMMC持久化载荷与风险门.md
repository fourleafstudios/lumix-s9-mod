# 10 — eMMC 持久化载荷：机制解析与风险门（探索报告）

> 状态：**实验性，未上真机**。本文档记录 2026-12 全套机制逆向结论与自研载荷实现；写入 eMMC 属改固件行为，有变砖风险，仅限自用实验机。

## 1. 免电脑化的唯一路线

相机原厂启动链对 eMMC/NAND 内容**不做签名校验**（签名只发生在 .UPD 解包阶段），这是 eMMC 路线成立的全部基础。SD 卡路线（mls9txt）已验证但触发需串口；只有把 loader 写进 eMMC 才能实现开机自动拉起。

## 2. 官方 persistent 7 步链机制（反汇编 + 真值验证）

官方载荷（`magiclumix/11_载荷_PAYLOADS/`）通过 7 个 install writer 依次改写 eMMC：

| 步骤 | 目标扇区 (eMMC) | 作用 |
|---|---|---|
| install-1 | 0x3ABB200 | 桥接 stock 压缩流尾（写回同内容，保流完整） |
| install-2..5 | 0x3ABB400..A00 | 写入 4×512B imgs（loader + glue 沉积） |
| install-6 | 0x2CC0000 | 改容器头：declared +0x777，output +0x770 |
| install-7 | 0x308DC00 | Startup call 补丁：0x11CA5E4C4 → bl 0x11E5AA900 |

坐标映射：eMMC = cp 文件偏移 + 0x2CC0800；cp 文件不含 8B 容器头。stock 流止于 eMMC 0x3ABB39E，其后 98B FF gap。

**writer 桩**（install-N 文件，1152B）：入口 `cmp w0,#1` 门 → 清 mailbox 0x11E5AA08..AA48 → `emmc_read=0x11CB45340(off,buf,0x200)` 对 7 个相关扇区做 FNV 校验 → `emmc_write=0x11CB45060(src,off,0x200)` → 复验 → 状态机写 mailbox/record 0x11E5AAA00。

**FNV 链表**（写代码必须逐链重算）：
- TAB_A@0x228：8 dwords = 7 扇区 BEFORE 态 FNV + 0 终止；
- TAB_B@0x464：7 dwords = AFTER 态 FNV；
- install-N 的 TAB_A = install-(N-1) 的 TAB_B；未写扇区态 = FF（FNV(512×FF)=0x1dfdf7c5）；
- install-1 特例：TAB_A[7]=0x2cc0000，TAB_B 全零。

**开机沉积机制**：解压器 output-driven 解到 declared 末；install-6 把 declared 从 14658462 扩到 14660373（+0x777），输出从 36127440 扩到 36129344（+0x770）。流尾 token 0xFF 链（ll=15+97×255=24750）的 literals 被 clamp 到输入剩余 → **imgs[1:] RAW COPY 到 RAM 0x11E5AA2D0 起**。python lz4.block.decompress 无法复现该宽容 clamp。

**glue 语义**（vendor 与自研一致，全部绝对指针、内容位置无关）：初始化 record 0x11E5AAA00 = 'S9RP'/0/0/0x210 → blr 0x11E5AA400（stub）→ 返回后 [AAA04]=w0、[AAA08]='S9RP'+1 → x0=0x11CA58C10 → br x0。唯一硬约束：glue 本体落 RAM 0x11E5AA900（install-7 bl 目标）。

## 3. 自研实现（tools/mls9emmcd.py）

- stub 552B @RAM 0x11E5AA400（imgs k=305）：读 `A:\S9AUTO.TXT` → 解析 eq 行 → qword 写入（EEPROM 0x0F810000..0x0F9163FF 护栏）→ dsb + ic iallu 0x11C339188。与串口方案同一份 TXT，可直接复用 daily 包。
- glue 124B @RAM 0x11E5AA900（imgs k=1585）：全自写，帧指针用 SP 相对（vendor 同款）。
- imgs 2048B：k=0=0x00 终止符；k=1..1813 在 declared 内 → RAM 0x11E5AA2D0..0x11E5AA945。
- `python mls9emmcd.py build` → dist_emmc/（install-2..5 重写镜像+FNV 链，install-1/6/7 用 vendor 原样）。
- `python mls9emmcd.py selftest` 4 段全 PASS：①stub 反汇编自检 ②unicorn 仿真 stub（读写/护栏/中止）③imgs 布局验证（k→RAM 映射 + FF 链存在）④FNV 链核对（TAB_A=prev TAB_B、AFTER 链式更新）。
- 额外端到端仿真：glue→stub→record/回写/状态块全部符合预期（unicorn）。

实现期修掉的编码 bug（复用价值）：add_imm 负数未转 sub；movk shift 参数按位偏移（16/32/48）而非 hw 档（1/2）；glue 帧必须 SP 相对（x29 在 bl 入口是垃圾）。

## 4. 风险门（写 eMMC 前必读）

1. **不可逆风险**：emmc_write 直接改 eMMC 扇区，无备份分区；install-2..5 区写坏 → 开机解压流断裂 → 变砖。写错 FNV 链 writer 会主动拒写（校验失败），这是第一道保护。
2. **固件升级覆盖**：官方 .UPD 升级会重写 0x2CC0000 头与 Startup call 扇区，payload 失效但不回滚（install-7 的 bl 已被覆盖则静默失效）。
3. **与串口方案的关系**：stub 读的就是同一份 S9AUTO.TXT（SD 卡）。eMMC 只固化「触发」，业务补丁仍在卡上——拔卡回原厂仍成立。
4. **上真机前置条件**：整机供电稳定（写入中途断电=变砖）、串口可用（观察 mailbox/record 状态机）、先在 install-2 单步验证 FNV 校验路径再放全链。
5. **回滚路径**：重刷官方固件可完全恢复（install-7/6 扇区被 .UPD 重写）。

## 5. 结论

机制层已全部打通并仿真验证；是否上真机属风险决策，留待主人拍板。
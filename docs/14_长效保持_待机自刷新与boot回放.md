# 14 长效保持：待机自刷新 + boot 阶段快照回放

> 目标：**补丁放卡上，开机自动生效，不用每次插电脑。**
> 工具：`tools/mls9keep.py`（配套 `tools/mls9emmcd.py` 的 7 步 eMMC 链）

---

## 1 为什么"长效保持"本来就成立

相机正常电源开关**不是冷启动，是挂起到内存（suspend-to-RAM）**：主控把 DRAM 切进
self-refresh，保持内容，下次开机直接从原地继续。只有**真正断电**（拔电池 / 拔电源
且电池取出 ≥5 秒）才会冷启动。

同代机（S5II / DC-S9）双方向证据：

| 证据 | 内容 |
| --- | --- |
| 活体 A/B 实测 | 两次正常电源开关后 `0x1_C8C0_F000`(96B) 与 `0x1_C8C0_0000`(256B) **逐字节零差异**；拔电池 ≥5s 后两页全 `0xFF` |
| loader1 字符串 | S9 的 `分区01_一级引导_loader1.bin` 里只有 `ddrphy_quickboot start` / `ddrphy_fulltraining start` / `ddrphy_exit_retention start` / `ddrphy NG` / `ddrphy OK` 五个 DDR 串 |
| 保留模式选择字 | loader1 读 `0x0840_06CC`：0=quickboot / 1=fulltraining / 2=exit_retention；活体值为 **2** |

结论：**RAM 里的补丁天然活到下一次开机**（这正是 s5-unlocker 那类"关机后仍生效"的
RAM 表补丁能成立的根本原因）。真正缺的只有一环——**冷启动后自动把补丁写回 RAM**。

---

## 2 三层结构

```
┌─ eMMC（一次性写，不可逆）─────────────── 由 mls9emmcd.py 的 7 步链承载
│   install-1..5  → 把 512B 镜像写进 0x3ABB200/400/600/800/A00
│   install-6     → 改写压缩流头，让解压器多解出 0x770 字节
│   install-7     → 把 Startup 里的调用改成 bl 0x11E5AA900
│                    ↓ 开机时
│   boot glue（148B @ RAM 0x11E5AA900）
│     1. 初始化 record（'S9RP' / 0 / 0 / 0x210）
│     2. blr boot 段（读卡回放补丁）
│     3. blr 原 stub（原厂业务补丁 / 可选）
│     4. record[+4]=w0, record[+8]='S9RP'|1
│     5. br 0x11CA58C10（交回原厂流程）
└─ SD 卡（可随时改，拔掉即 100% 原厂）
    A:\S9KEEP.DAT   快照：magic + 版本 + 条数 + FNV-1a32 + N×(va_lo, value)
```

**分工红线**：eMMC 只承载 boot glue + boot 段（固件级、一次性）；**所有业务补丁都在
卡上的 S9KEEP.DAT 里**。改补丁只改卡文件，不用重刷 eMMC。

---

## 3 boot 段做了什么

入口 `0x11E5AA653`（imgs k=900），418 字节，全程只用 caller-saved 寄存器。

1. `stp x29,x30 / x25,x24 / x27,x26` 压栈保护（**必须**：段内会 `bl read_file` 与 `bl ic iallu`）
2. `read_file("A:\\S9KEEP.DAT", 0x11E5AB400, 0xB000)` → 返回 ≤0 即 `-0xEEE1`
3. 头校验：magic `S9KP` (`0x504B3953`) / `ver==1` / `count ≤ 664`，失败 `-0xEEE2`
4. body 全量 FNV-1a32 与头部记录值比对，失败 `-0xEEE3`
5. 逐条回放：`va_lo ∈ [0x0F810000, 0x0F916400)` → **立刻中止**返回 `-0xEE01`（EEPROM 护栏）；
   否则 `x23 = va_lo + 0x1_0000_0000` → `str w12,[x23]` → `dc cvac`
6. `dsb sy` → `bl 0x11C339188`（原厂 `ic iallu; dsb sy; isb; ret`）→ `w0=0` → 恢复寄存器 → `ret`

失败码一览：

| 返回值 | 含义 |
| --- | --- |
| `0x00000000` | 成功 |
| `0xFFFF11FF` | `-0xEE01` EEPROM 护栏命中（已中止，前序记录已写入） |
| `0xFFFF111F` | `-0xEEE1` 读卡失败（文件不存在 / read_file 返回负） |
| `0xFFFF111E` | `-0xEEE2` 头部校验失败（magic/版本/条数） |
| `0xFFFF111D` | `-0xEEE3` FNV 校验失败（文件被改坏） |

**失败即退化**：任何失败码都只是"这次补丁不生效"，原厂流程照常继续（glue 无条件
`br 0x11CA58C10`）。所以**运行期不会变砖**。

---

## 4 快照格式 S9KEEP.DAT

```
偏移  长度  内容
0x00   4    magic  b"S9KP"           （小端 u32 = 0x504B3953）
0x04   4    ver    1
0x08   4    count  记录条数（≤ 664 = REC_MAX）
0x0C   4    fnv1a32(body)            （对 0x10 起的全部 body 逐字节算）
0x10   8×N  记录：va_lo(u32) + value(u32)
```

* `va_lo` 只存目标 VA 的**低 32 位**（高 32 位恒 `0x1`，由 boot 段加 `0x1_0000_0000`）。
* 记录按 VA **升序**排列：64 位量的低半必先于高半写入，不会产生 8 字节混合态。
* daily 包实测 **604 条 / 4848 字节**。

---

## 5 落地内容（dist_emmc）

imgs 2048B 布局（`imgs[k]` → RAM `0x11E5AA2D0 + (k-1)`）：

| 区段 | imgs 索引 | RAM | 说明 |
| --- | --- | --- | --- |
| 终止符 | k=0 | — | `0x00`，EXT 链在此收尾（98×FF + 它 = 24750 字面量 clamp） |
| stub | k=305..857 | `0x11E5AA400` | 原厂业务补丁桩（来自 `mls9emmcd.build_stub()`，552B） |
| boot | k=900..1317 | `0x11E5AA653` | 本次新增的快照回放段（418B） |
| glue | k=1585..1733 | `0x11E5AA900` | 三段式 chain glue（148B），install-7 的 bl 目标 |

扇区写入面（与 `mls9emmcd` 完全一致，无新增写面）：

| 步 | eMMC 扇区 | 内容 |
| --- | --- | --- |
| install-1 | `0x3ABB200` | 桥接 stock 流尾（保流完整） |
| install-2..5 | `0x3ABB400/600/800/A00` | imgs 四片，各 512B |
| install-6 | `0x2CC0000` | 压缩流头：out `36127440→36129344`(+0x770)、declared `14658462→14660373`(+0x777) |
| install-7 | `0x308DC00` | Startup call `0x11CA5E4C4` → `bl 0x11E5AA900` |

---

## 6 三种装法

### 6.1 先验证快照内容（不需要 eMMC，安全）

```bat
python mls9keep.py verify                          # 604 records, 0 mismatch
python s9direct.py install --pack daily            # 现有稳定通路注入同一批站点
python s9direct.py status                          # 逐条看 PATCHED
```

快照的 604 条记录与 `s9direct.py` 实际注入的 316 ops 已逐条比对，零差异
（`S9KEEP.DAT` 只是同一批 (va, value) 的二进制形式）。
**这一步能过的站点集合，boot 段回放（同样地址、同样值）也必过。**

> 历史注记：SD 卡文本通路（`mls9txt.py push/run`、XMODEM 上卡 + `script` 触发）
> 已整体归档到 `archive/sd_activation/`。归档理由见该目录 README：
> 卡类型/批次差异导致静默丢块、`script` 提前返回、某些地址让 shell 线程崩掉后
> 整段后续指令作废 ——「不报错但也没写进去」比直接报错更贵。
> 现行稳定通路是 `tools/s9direct.py`（直连原始注入）与 Web 端。

### 6.1b G5 闭环（装之前必跑）

eMMC 载荷装上去之后，唯一有保证的回滚是官方 `.UPD`。官方包能不能在载荷态跑起来，
是 docs/11 的 G5 硬门 —— **没验过就不该装机**。完整流程见 docs/15，工具在
`mls9keep.py` 的 `p1` / `p2` / `g5` / `sectors` / `backup` / `stage`。

最短路径：只装 P1 探针（5 行幂等 eq，零副作用）→ 拔卡 → 试刷官方 `.UPD` →
用 `g5` 的六条判定读结果。六条全过再回来装 P2。

### 6.2 装 eMMC（一次性，做完就不用再插电脑）

```bat
python mls9keep.py build
rem 产物在 dist_keep\emmc\：install-1..4 + install-6
python mls9emmcd.py selftest
rem 真机：按 docs/10 的 7 步顺序单步写，先只写 install-1 验证 FNV 链
```

### 6.3 之后换补丁

```bat
rem 改 mls9txt 的补丁集 → 重新生成快照 → 只换卡上的 S9KEEP.DAT
python mls9keep.py build
rem 把 dist_keep\S9KEEP.DAT 拷到卡根目录，覆盖旧的即可
```

**eMMC 一步都不用再动。** 改错了最简单的恢复 = 拔卡（boot 段读不到文件返回
`-0xEEE1`，原厂流程照走）。

---

## 7 验证门（每一段都有）

| 门 | 命令 | 判据 |
| --- | --- | --- |
| 汇编正确性 | `mls9keep.py selftest` 第 1–5 段 | boot 段反汇编 + 单段仿真：两条补丁落盘、护栏行中止、返回 `-0xEE01` |
| 端到端链接 | `mls9keep.py selftest` 第 6 段 | glue→boot→stub：record 四字全对、两条补丁落盘、最终 pc=`0x11CA58C10` |
| 快照内容 | `mls9keep.py verify` | 604 records, 0 mismatch |
| 卡上文本通路 | `mls9txt.py run` + `mlunlock_s9.py status` | 8 条 PATCHED |
| eMMC 链 | `mls9emmcd.py selftest` | 5 段全 PASS |
| 真机 | 按 docs/10 单步 | 先 install-1 → 断开门 → 版本 dump 核对 |

第 6 段是这一轮新加的**永久回归门**，专门防 callee-saved 寄存器污染：

* boot 段污染 `x29/x30` → LR 被 `bl read_file` 覆盖，`ret` 回不到 glue，实测表现为
  **在 boot 段内部无限自循环**（`br x16` 之后又回到 head 校验）。
* boot 段污染 `x19` → glue 写 record 时落到 `0x11E5AB400`（缓冲区）而不是 `0x11E5AAA04`。
* boot 段污染 `x20` → glue 的 `'S9RP'` 常量丢失，`record[AAA08]` 退化成 `0x1`。

---

## 8 会不会变砖

**运行期：不会。** boot 段所有失败路径都只是返回负码，glue 无条件交回原厂。

**写入期：会有风险**，与 `mls9emmcd` 完全同一套（见 `docs/11_风险评估_eMMC载荷.md`）：

* 载荷本身只多占 eMMC 里本来就属于"我们的 imgs"的 4 个扇区，**没有新增写面**
* 真正的不可逆风险集中在"往扇区写这几百字节"这一动作（写错/断电/版本不符）
* 恢复兜底：重刷官方固件；拔卡即 100% 原厂

---

## 9 与旧路线的对照

| 路线 | 每次开机要电脑？ | 可逆性 | 状态 |
| --- | --- | --- | --- |
| `mls9txt.py` 文本脚本（串口 push + script） | **要** | 断电即恢复 | 已真机验证（15 档 11 PASS） |
| `mls9c1.py` 二进制容器 | 要（且不生效） | — | 真机证伪 |
| `mls9keep.py` + eMMC 7 步链（本方案） | **不要** | 拔卡即原厂 / 重刷固件 | 仿真全 PASS，待真机 |

---

## 10 已知局限

1. **相机正常关机是待机，不是断电**。如果你把电池拔了（或电池耗尽），冷启动走的仍是
   这条链——boot glue 照跑，从卡上重新回放，行为一致。
2. **开机时卡必须在位**。不在位 → `read_file` 返回负 → `-0xEEE1` → 补丁不生效，相机
   照常开机。这是设计上的安全退化，不是故障。
3. **S9KEEP.DAT 必须放卡根目录**，路径写死 `A:\\S9KEEP.DAT`（FAT 根，8.3 之外的长文件名
   也支持，但不要放进子目录）。
4. **快照不包含 reclim 那两条**（与 `mls9txt` daily 包一致，刻意排除）。
5. eMMC 写入**只能做一次**在主力机上——建议先在一台可牺牲的机器上跑通全链。

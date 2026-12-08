# 15_G5 闭环测试：装载荷 → 拔卡 → 试刷官方 .UPD

> 目标：用官方 `.UPD` 把 eMMC 恢复成原厂态，**验证载荷态可逆**。
> 这是 eMMC 路线唯一决定「能不能上真机」的硬门（docs/11 的 G5）。

---

## 0. 先读这段

G5 任一条判定不成立，意味着：装过载荷的机器不能用官方包恢复，只剩「串口回写 7 个扇区」或「拆机 eMMC 离线编程」。所以 G5 **必须在装机之前**跑一遍。

先闭环、后装载荷，是这个方案唯一安全的顺序。

---

## 1. 三阶段产物（`D:/DSH/work/s9g5/`）

| 阶段 | 目录 | 内容 | 目的 |
|---|---|---|---|
| P1 探针 | `s9g5/P1/` | `S9PROBE.TXT` 150B + `emmc/install-2..5` + `emmc/install-6` | 验证沉积+拉起全通路，**零副作用** |
| P2 快照 | `s9g5/P2/` | `S9KEEP.DAT` 4848B + `S9PROBE.TXT` + `emmc/` 同上 | 真链路（boot 重放快照 + 业务 stub） |
| P3 G5 | — | 无载荷 | 拔卡 + 官方 `.UPD` 刷写，判定可逆性 |

重建：

```bash
cd D:/DSH/work/lumix-s9-mod
python -X utf8 tools/mls9keep.py p1
python -X utf8 tools/mls9keep.py p2
python -X utf8 tools/mls9keep.py g5        # 判定清单
python -X utf8 tools/mls9keep.py sectors   # 回滚扇区表
python -X utf8 tools/mls9keep.py backup    # dist_g5/rollback/sector_plan.txt
python -X utf8 tools/mls9keep.py stage --stage p1_probe --to D:/DSH/work/s9g5/P1
python -X utf8 tools/mls9keep.py stage --stage p2_snapshot --to D:/DSH/work/s9g5/P2
```

---

## 2. P1 探针：为什么先跑它

`S9PROBE.TXT` 只有 5 行，每行写回该地址的**原厂现值**：

```
eq 11c99e7d0 54fffda97100201f
eq 11f0ed7f8 1a80002152a81801
eq 10f9fef20 000000000004000b
eq 11e5b4000 000000000009009a
eq 11c44ba70 0000000000000153
```

性质是幂等：写进去的值等于已有值，成功与否都不改相机行为。用途是证明 `install-2..6 → eMMC → 解压 → RAM → glue → stub → read_file` 这条链真的通了。

判据：开机进服务模式，`dq` 这 5 个地址仍是原厂值；状态块 `0x11E5AB000` 的 applied 计数增加；串口无异常重启。

探针不通就别上 P2。

---

## 3. P2 快照：真链路

imgs 2048B（全部落在 declared 内）：

| 偏移 | 长度 | 内容 | RAM 落点 |
|---|---|---|---|
| k=0 | 1B | `0x00`（FF 链终止符） | — |
| k=305 | 552B | 探针 stub（读 `A:\S9PROBE.TXT`） | `0x11E5AA400` |
| k=900 | 418B | boot 段（读 `A:\S9KEEP.DAT`） | `0x11E5AA653` |
| k=1497 | 552B | 业务 stub（读 `A:\S9AUTO.TXT`） | `0x11E5AA8A8` |
| k=1585 | 148B | chain glue | `0x11E5AA900`（硬约束） |

顺序：glue → 探针 stub（5 行幂等写）→ boot 段（604 条 qword 重放）→ 业务 stub（`S9AUTO.TXT`）→ 交回 `0x11CA58C10`。

卡上需同时有 `S9PROBE.TXT`、`S9KEEP.DAT`、`S9AUTO.TXT`。任一缺失不会崩：boot/stub 都写错误码到 `0x11E5AB000` 后返回负值（`-0xEE01` EEPROM 护栏 / `-0xEEE1` 读卡 / `-0xEEE2` 头校验 / `-0xEEE3` FNV），glue 无条件交回原厂。

---

## 4. 安装步骤（逐步确认，不要一把梭）

### 4.0 前置硬门

- G1 版本锁定：`version` 必须 `DC-S9` + `0210`，分区 05/06/09 与 `data/patch_inventory.json` 一致。
- G2 供电：稳压源 + 假电池，全程不断电。断电写 eMMC 是唯一真正会变砖的动作。
- G4 备份：先按第 6 节把 7 个扇区读出来存盘。
- G6 Startup 时机：`0x11CA5E4C4` 被调用时文件系统已挂载。

### 4.1 进服务模式拿串口

1. 关机 → 按住 **回放 + AF-ON + 下方向键** → 拨电源 → 枚举为 `04DA:2370`。
2. `python tools/mlservice.py enable-console --confirm`（写 RAM `9340=1`，纯 RAM，断电归零）。
3. 拔插 USB → 出现 `COMx`；`version` 回 `DC-S9` / `0210`。

### 4.2 eMMC 写入（install-1 → 2 → 3 → 4 一步一验）

顺序写，每步之后核对状态机 `record @ 0x11E5AAA00`（`S9RP` 魔数 + `index` + `status`）。install-N 的 writer 自己会做 BEFORE FNV 校验，任何一环对不上就在写之前中止 —— 不会变砖，但会白跑。

install-6 承载完整 imgs（14661376B），install-7 改 Startup 的 bl 目标到 `0x11E5AA900`。

---

## 5. P3：G5 判定

### 5.1 操作

1. **拔卡**。载荷在 eMMC，拔卡不影响它运行；探针 stub 的 `read_file` 会失败返回 `-0xEEE1`，glue 照样交回原厂 —— 这本身就是一条有效观测。
2. 按原厂升级规定的方式喂官方 `.UPD`（各机型菜单路径不同，按自己的操作）。
3. 等完成 → 自动重启 → 进正常 UI。

### 5.2 六条判定

| # | 检查项 | 期望 | 不成立的后果 |
|---|---|---|---|
| 1 | `.UPD` 是否被接受 | 不报 Bad magic / 版本过低 | 无法用官方包恢复 |
| 2 | 刷完是否自动重启进 UI | 正常开机 | 卡在升级态 = 高危 |
| 3 | `u32 @ 0x2CC0000` | `0x022742D0`（stock 输出长度） | install-6 头部改动未被覆盖 |
| 4 | `u32 @ 0x2CC0004` | `0x00DFAB9E`（stock declared） | 同上 |
| 5 | `0x308DC00` 的 Startup bl | 回到 stock 目标（非 `0x11E5AA900`） | boot 钩子残留 |
| 6 | 拔卡后开机补丁是否生效 | **不生效** | 载荷未被清除 |

对照命令：

```bash
python -X utf8 tools/s9direct.py status    # 业务站点是否回到 STOCK
python -X utf8 tools/mls9keep.py sectors   # 7 个扇区的期望值
```

### 5.3 怎么读结论

- 六条全过 → G5 成立 → 载荷态可逆 → eMMC 路线可以上真机。
- 第 1/2 条不过 → 官方包在载荷态被拒 → 只剩串口回写或拆机 → **不要上真机**。
- 第 3/4/5 条不过 → 包被接受但没覆盖载荷区 → 载荷残留，同样不可逆。

---

## 6. 回滚

### 6.1 备份（装机前必做）

`mls9keep.py backup` 生成的 `dist_g5/rollback/sector_plan.txt` 是读取计划：用 `emmc_read = 0x11CB45340(offset, buf, len)` 把 7 个扇区读进 `0x11E5AB400` 起（共 3584B），再用 `dq` 通道抓到电脑存盘。

七个扇区：

| 偏移 | 是什么 |
|---|---|
| `0x02CC0000` | 分区 06 容器头（8B：输出长度 + declared） |
| `0x03ABB200` | install-1 镜像（stock 流尾 + 98B FF） |
| `0x03ABB400` | install-2 镜像 |
| `0x03ABB600` | install-3 镜像 |
| `0x03ABB800` | install-4 镜像 |
| `0x03ABBA00` | install-5 镜像（vendor 原样保留） |
| `0x0308DC00` | Startup call（`0x11CA5E4C4` 的 bl 目标） |

### 6.2 回写

`emmc_write = 0x11CB45060(src, offset, len)`，**按扇区倒序**写回（先 `0x308DC00`，最后 `0x2CC0000`），每步写完立刻 `emmc_read` 复验 FNV。

### 6.3 三层恢复优先级

1. 官方 `.UPD`（G5 成立时最干净）。
2. 串口回写 7 扇区（需要服务模式还活着）。
3. 拆机 eMMC 离线编程（最后兜底）。

---

## 7. 风险提示

**R1 写入字节错**：FNV 链任一环写错，writer 在写之前中止。不变砖，但会反复失败。本仓库的链已由 selftest 第 7 段覆盖。

**R2 断电**：唯一真正不可逆的风险。写 eMMC 期间断电可能留半写扇区。必须稳压源 + 假电池。等级：高。

**R3 头/Startup 写错**：`0x2CC0000` 与 `0x308DC00` 是启动链要读的位置，写坏就不开机，回滚只剩拆机。

**R4 固件版本不符**：`0210` 之外的版本，地址偏移全部对不上。动手前必须 `version` 确认。

**R8 EEPROM 误写**：`0x10F810000..0x10F9163FF` 是禁区。boot 段运行期有护栏（返回 `-0xEE01`），但手写 `eq` 命令没有。

**R11 半改状态**：只装了 install-2 就拔卡，相机处于「glue 在、payload 不全」状态。本方案对此安全：glue 无条件交回 `0x11CA58C10`，相机照常开机，只是补丁不生效。

一句话：**运行期不会变砖；只有「写 eMMC 这个动作本身」会。**

---

## 8. 最短路径

1. 装 `s9g5/P1/` → 开机 → 探针跑通 → `status` 看到通路 OK。
2. **先别装 P2**：直接拔卡 + 官方 `.UPD` 试一次（P1 已经把 install-6/7 的头部与 Startup 改动落地，足以验证 G5）。
3. G5 六条全过 → 回来装 P2。
4. 任一条不过 → 停下，先解决「官方包不接受载荷态」，否则永远不可逆。

第 2 步是关键：**用最小的载荷（探针）去测最大的风险（可逆性）**。

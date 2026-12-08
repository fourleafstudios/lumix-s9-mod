# experimental_hfr_120p_untested ｜ 高帧率 100/120p 探针档（探索版 · 未实测）

> ## ⚠️ 全部内容为「探索版 · 未实测」
> 本目录里的 10 个档位，**没有一档在 DC-S9 真机上拍过一分钟的片**。
> 它们只在离线固件镜像上编译并通过 `selftest`（几何 qword 对齐），
> **不属于** `data/verified_modes_manifest.json` 的 PASS 清单（那里是 13 条 PASS + 1 条待拍 S13）。
> 使用前请默认它会 **冻机 / 按录即锁 / 录 1–3 秒停 / 绿边花边**。

---

## 一、这里有什么

| 文件 | 作用 |
|---|---|
| [`tools/mlmode_s9_hfr_exp.py`](tools/mlmode_s9_hfr_exp.py) | 抽取出的 10 个 `[EXP-E1..E10]` 高帧率探针引擎，独立 CLI（`list` / `selftest` / `install` / `status` / `restore`） |
| （无独立 WIP 快照） | 抽取时的工作副本未单独留档；10 档源码已连辅助函数一并逐字提取进上面这个引擎文件（`selftest` 10/10 通过即为证），主 `tools/mlmode_s9.py` 已还原到已发布的 15 档 HEAD 版本 |
| `README_HFR_120P_UNTESTED.md` | 本文件 |

引擎 **不 import 主 `tools/mlmode_s9.py` 的 MODES**，也不往主引擎里塞档位；两侧完全并列，随时可以删掉整个目录而不影响已验证链路。它只 `import mlprores` 这类共享库（通过 `sys.path` 指向仓库正式 `tools/`），不改动这些共享文件。

## 二、为什么单拎出来

主引擎 `tools/mlmode_s9.py` 的 `MODES` 曾在一段时间的工作区里被塞进了这 10 个 120p/100p 探针（15 → 25 档）。而 `tools/webgen/_emit_payload.py` 是 `for key in sorted(mlmode_s9.MODES)` 全量导出——只要有人重跑生成器，页面第 3 步下拉会从 15 项变 25 项，10 个未验证探针就暴露给了普通用户。所以把它们从主链路摘出来，单独归档在这里。

## 三、10 个探针档

都是在冲「全画幅 120p / 6K 100p」这类硬件上限，靠改传感器驱动（`drv`）、调水平/垂直消隐行数（`h374`/`h384`）、改切片数（`2t` = 2-tile）逼近像素率极限。像素率已逼近单核/整机带宽上限的，风险标「高」。

| 键 | 目标输出 | 驱动 / 时序手段 | 像素率 | 风险 |
|---|---|---|---|---|
| `24k_og_120p_h374` | 2.4K OG 2400×1600 @119.88p | drv=0x09 374×2142/ws60 | 460 MP/s | 中（时序探针） |
| `3kog_120p_h374` | 3K OG 2880×1920 @119.88p | drv=0x09 374×2142 V-blank safe，1-col | 663 MP/s | 中高 |
| `3kog_120p_h384` | 3K OG 2880×1920 @119.88p | drv=0x09 384×2086/ws58 H-blank safe，1-col | 663 MP/s | 中高 |
| `3kog_120p_2t` | 3K OG 2880×1920 @119.88p | 2-col 1440+1440 L5.2 200M | 331 MP/s/核 | 中（双核分担） |
| `3k169_120p_stock` | 3K 16:9 2880×1600 @119.88p | drv=0x09 **库存 455×1760/ws62 完全不改** | 552 MP/s | 中（基线对照） |
| `3k169_120p_h374` | 3K 16:9 2880×1600 @119.88p | drv=0x09 374×2142/ws60（对照 E2） | 552 MP/s | 中（对照） |
| `cs6k_100p_stock18` | 6K Wide 5952×1280 @100p | drv=0x18 库存 PAL 100p 600×1600，2-col | 762 MP/s | 中高 |
| `cs6k_120p_04` | 6K Wide 5952×1280 @119.88p | drv=0x04 1×3 520×1540/ws200 | 913 MP/s | **高** |
| `cs46k_120p_2t` | 4.6K CS 4608×1920 @119.88p | drv=0x04 1×3 520×1540，方形 2.40:1 | 1061 MP/s | **高** |
| `cs6k_100p_0c` | 6K US 5952×1792 @100p | drv=0x0C 1×1 真无 binning 384×2500 | 1067 MP/s | **高** |

> 注意：本目录是 **4:2:0 HEVC 高帧率探针**，与隔壁 `experimental_422_untested/`（H.264 4:2:2 `x422_*` 试验档）是两码事，别混。

## 四、用法

```bash
# 看清单
python -X utf8 experimental_hfr_120p_untested/tools/mlmode_s9_hfr_exp.py list

# 只看编译结果（绝不碰相机）
python -X utf8 experimental_hfr_120p_untested/tools/mlmode_s9_hfr_exp.py install 3kog_120p_h384 --dry-run

# 真机试装（务必先 --dry-run 看 qword 数）
python -X utf8 experimental_hfr_120p_untested/tools/mlmode_s9_hfr_exp.py install 3kog_120p_h384 --port COM3 --no-lv
```

## 五、⚠️ 可能的异常（动手前逐条读完）

| # | 异常 | 触发条件 | 表现 | 处理 |
|---|---|---|---|---|
| 1 | 取景冻死 | 时序/切片与编码器失配 | 画面定格，水平仪图标仍在动 | 扣电池 5 秒 |
| 2 | 按录即锁 | 编码器初始化失败 | 按 REC 整机无响应 | 扣电池 5 秒 |
| 3 | 录制中 1–3 秒停录 | stride/行数不合法 | 自动停录，文件 0 字节或不可播 | 扣电池 5 秒，删废片 |
| 4 | 绿边 / 花边 / 错位 | 非 64 对齐宽度、blank 越界 | 右侧竖条/色块/拖影 | 换对齐档；扣电池 |
| 5 | 文件无法播放 | 容器头与码流不匹配 | 相机能录、电脑打不开 | ffprobe 确认 pix_fmt，废片不可救 |
| 6 | Live View 黑屏 | 非 `--no-lv` 时热写 LV | 取景黑、菜单正常 | 扣电池，改 `--no-lv` 重装 |
| 7 | 高温 / 风扇狂转 | 高像素率长时间跑 | 发热明显、自动中断 | 单次测试别超 10 秒 |

**复原口径（100% 有效）**：关机 → 取电池 → 等 5 秒 → 装回 → 开机。全部补丁在 RAM（100% RAM-only），断电即消失，**不写 Flash、不变砖**，唯一代价是本次片子可能废。

## 六、验收流程（探针成功后）

```bash
# 1) 确认像素格式真是 4:2:0 10-bit
ffprobe -v error -select_streams v:0 -show_entries stream=codec_name,profile,pix_fmt -of default=nw=1 CLIP.MOV
# 2) 几何 / 唯一性复核（与已验证档同一把尺子）
python -X utf8 tools/analysis/hfr_verify.py --dir H:/DCIM/<目录> --ref P1057891.MOV --clips <新片段>.MOV --labels <探针键>
```

只有 `pix_fmt=yuv420p10le` **且** `k=sx/sy≈1.0000` **且** 无复制帧，才算这一档真通了；届时把结论写进 `data/verified_modes_manifest.json`，再同步 README 与 `docs/03`，**在那之前本目录永远标注「探索版 · 未实测」**。

## 七、隔离红线（同义提醒）

- 这 10 档 **不要** 再塞回 `tools/mlmode_s9.py` 的 `MODES`，**不要**出现在 `mlmood.py list`，**不要**参与 `preflight`，**不要**进 `payload.js`；
- 写文档/汇报时一律写「`EXP-E*`（试验/未实测）」，不要写成「S9 支持 3K 120p」；
- 某档实测通过后，按它正式实现进 `tools/mlmode_s9.py` 并升 `S14+`，本目录只保留「已试过且失败/待试」的历史。

---

## 2026-12-09 · NTSC 3K 高帧实测结论（全部失败，已归档）

- **E2 `3kog_120p_h374`**（2880x1920 @119.83p，374x2142 合成时序）：REC 后画面冻死，看门狗复位 → `FAIL_SENSOR_READOUT_FREEZE`
- **E3 `3kog_120p_h384`**（2880x1920 @119.847p，384x2086）：取景/起停正常，成片绿红马赛克 → `FAIL_CORRUPT_FRAMES`
- **E5 `3k169_120p_stock`**（2880x1600，原厂 455x1760 时序，1-col）：同样绿红马赛克 → `FAIL_CORRUPT_FRAMES`
- **E11 `3k169_120p_2t`**（2880x1600，原厂时序，2-col 1440+1440）：按 REC 机身直接重启 → `FAIL_ENCODER_THROUGHPUT_RESET`
- **`3kog_120p_clk96_b`**（385x2080）：未测（跳测），挂起为二次开发候选。

**结论**：本机 119.88p 可支撑的读出高度上限 = 半高 HFR 驱动 `drv=0x17` 有效窗 3032x1176；2880x1600 / 2880x1920 全高走 119.88p 四种时序/切片组合全灭。可用 120p 仅 `S8 (1920x1080)` / `S9 (2880x1152 CS)` / `S10`。

完整三段台账（成功/失败/挂起）见 `docs/23_实验记录_成功·失败·挂起.md`；逐档证据与根因在 `data/verified_modes_manifest.json` 的 `verified_negative_boundaries` / `closed_tracks`。

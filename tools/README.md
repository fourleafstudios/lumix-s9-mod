# tools/ — 运行工具与量化分析工具说明

## 一、主控与核心模块（100% RAM-only）

| 文件 | 对应课题 | 用途 |
|---|---|---|
| [`mlmood.py`](mlmood.py) | **总控入口** | 仅收录 2026-12-07/08 真机实测 **PASS 的 13 档功能**（S0b / S1 / S2-S7 / S8-S12）+ **1 档待实拍**（S13_2kog_60p），提供 `preflight / list / install / status / restore / restore-all`，默认对 `S2–S7` 附加 `--no-lv` 安全开关 |
| [`mlunlock_s9.py`](mlunlock_s9.py) | **S0b** | 机内原生 RTOS 菜单解锁：42 档 ProRes 422/HQ + 43 档 200–800M All-Intra + 4K Bank-7 补丁 |
| [`mlnr0_v2.py`](mlnr0_v2.py) | **S1** | 真 0% NR & 0% 锐化全链路 v2（28 条 4B 指令 / 11 个 ISP 阶段，修复 `ALPHASEL=1`） |
| [`mlmode_s9.py`](mlmode_s9.py) | **S2–S7** | 全画幅自定义录制模式引擎：6K CS (`cs6k_25p`)、4K CS (`cs4k_25p` / `cs4k_240`)、4K XPan (`cs4k_83`)、3K Open Gate (`3kog_2880` / `3kog_2976`) |
| [`fw_locate.py`](fw_locate.py) | 公共库 | 统一自动定位自备的 P05 / P06 / P09 固件镜像（支持环境变量、`firmware/` 与同级 `../magiclumix/20_固件数据_FIRMWARE/`） |
| [`mlprores.py`](mlprores.py) | 底层传输 | 串口控制台传输封装（`_open_console` / `_dq_bytes` / `_eq_bytes`）与原版 ProRes 派发器 |
| [`mlconsole.py`](mlconsole.py) | 底层串口 | Windows Win32 串口终端（HJ Shell, 115200 8N1） |
| [`mlservice.py`](mlservice.py) / [`mlusb.py`](mlusb.py) | 服务模式 | 冷机服务模式 USB (`04DA:2370`) 写 RAM `9340=1` 开启临时串口 |
| [`mls9txt.py`](mls9txt.py) | **SD 卡载荷** | 文本脚本生成器（取代 `mls9c1.py`）：`build --preset daily|menu|base --mode <key> --all` / `verify` / `list` / `push --files` / `run --file --wait --check`，产物 `dist_txt_card/` |
| [`mlbin.py`](mlbin.py) | 容器库 | S9C1 载荷容器格式编码/解码（**已证伪，保留作历史参考**：相机 `script` 是行导向文本解释器，不认二进制容器） |
| [`webgen/_emit_payload.py`](webgen/_emit_payload.py) | **网页载荷** | 从 `mlprores.py` / `mls9txt.py` / `mlmode_s9.py` 导出 schema 10 JSON（deflate-raw + base64），构建期逐模块校验；产物 `dist_web/payload.js` |
| [`mls9c1.py`](mls9c1.py) | 旧方案（废弃） | S9C1 二进制载荷编译器 + 两阶段 MDP 套件生成器，被 `mls9txt.py` 取代 |

## 二、量化验收分析工具（`analysis/`）

| 文件 | 用途 | 依赖 |
|---|---|---|
| [`analysis/nr_compare.py`](analysis/nr_compare.py) | 时间域噪声 + Laplacian 锐度批量对比 | `numpy`, `Pillow`, `scipy`, `ffmpeg` |
| [`analysis/nr_floor.py`](analysis/nr_floor.py) | 分位数静态噪声底（p5..p90，对画面运动免疫） | `numpy`, `Pillow`, `ffmpeg` |
| [`analysis/scene_pair.py`](analysis/scene_pair.py) | 同场景取景 RMS 差异配对检查 | `numpy`, `Pillow`, `ffmpeg` |
| [`analysis/mlfov_check.py`](analysis/mlfov_check.py) | 多尺度模板匹配 (`TM_CCOEFF_NORMED`) 视场倍率 `k` 与中心偏移校验 | `opencv-python`, `numpy`, `Pillow`, `ffmpeg` |
| [`analysis/mlfov_aspect.py`](analysis/mlfov_aspect.py) | 各向异性横向/纵向视场倍率 `sx / sy` 检测 | `opencv-python`, `numpy` |
| [`analysis/mlaffine.py`](analysis/mlaffine.py) | SIFT + RANSAC 仿射几何矩阵与方形像素比例 `sx/sy` 校验 | `opencv-python`, `numpy` |

### v1.1.0 新增

| 文件 | 用途 | 依赖 |
|---|---|---|
| [`analysis/hfr_verify.py`](analysis/hfr_verify.py) | Track E 成片一键验收：ffprobe 台账 + CLAHE-SIFT 配对互比 `k=sx/sy` + 100 帧唯一性 + 接触印相，落盘 `.json/.md/.jpg` | `opencv-python`, `numpy`, `ffmpeg` |
| [`analysis/doc_sync_v110.py`](analysis/doc_sync_v110.py) | 文档 v1.1.0 同步器（幂等；读 manifest / patch_inventory / hfr_verify.json 生成章节） | 标准库 |

### v1.2.1 新增

| 文件 | 用途 | 依赖 |
|---|---|---|
| [`analysis/doc_chroma_v121.py`](analysis/doc_chroma_v121.py) | 色度采样硬约束幂等注入器：README / docs/03 / docs/04 / manifest `chroma_sampling_policy` | 标准库 |

### v1.3.0 新增（试验分支）

| 文件 | 用途 | 状态 |
|---|---|---|
| [`mlmode_s9_422_exp.py`](mlmode_s9_422_exp.py) | H.264 10-bit 4:2:2 试验引擎（10 个 `x422_*` 档，复用已验证前 5 层，剥离 HEVC TILE） | ⚠ 探索版 · 未实测，需 `--force` 才能真机安装 |

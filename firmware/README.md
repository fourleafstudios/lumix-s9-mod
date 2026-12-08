# firmware/ — 固件校验镜像目录（不入库，设备所有者自备）

本项目遵循「**不附带、不分发任何厂商固件**」原则。`tools/mlmood.py preflight` 离线预检与各模块安装前的原厂字节构造需要只读访问 **DC-S9 FW 0210（V2.10）** 解包后的三个分区镜像。

## 所需文件与校验指纹

| 分区 | 推荐文件名 | 精确大小（字节） | MD5 校验值 | 运行期基址 (VA) | 用途 |
|---|---|---:|---|---|---|
| **P05** | `分区05_主程序_program.bin` | `46,923,776` | `a0f7e22fea6e7ac7aa0fd3cc191fb712` | `0x10F925E00` | `mlunlock_s9.py`（读取原厂 142 行总菜单表 `0x10FA00FB0` 与格式槽 `0x10F9FEF20`） |
| **P06** | `分区06_压缩主程序LZ4解压_compress_pr_unpacked.bin` | `36,127,440` | `048533a331de577fac2bbc2210198a17` | `0x11C336000` | `mlunlock_s9.py` / `mlnr0_v2.py` / `mlmode_s9.py` / `mlprores.py` 全部核心代码与表校验 |
| **P09** | `分区09_启动后3副本_postboot3_r.bin` | `8,257,536` | `2a328565b8102ccfefa020e430c4c928` | `0x11ECF6000` | `mlunlock_s9.py`（Bank-7 `0x11F0ED7FC`）与 `mlmode_s9.py`（Venus VCL 开关 `0x11EE172AC..42C`） |

## 自动查找顺序（`tools/fw_locate.py`）

工具会按以下顺序自动查找，无需手动拷贝即可复用同级 `magiclumix` 工作区镜像：

1. 环境变量：`P05_PATH` / `P06_PATH` / `P09_PATH`
2. 本仓库 `firmware/`
3. 本仓库 `20_固件数据_FIRMWARE/`
4. 同级工作区 `../magiclumix/20_固件数据_FIRMWARE/`
5. 上级 `firmware/` 或当前工作目录

## 手动指定示例（PowerShell）

```powershell
$env:P05_PATH = "D:\path\to\分区05_主程序_program.bin"
$env:P06_PATH = "D:\path\to\分区06_压缩主程序LZ4解压_compress_pr_unpacked.bin"
$env:P09_PATH = "D:\path\to\分区09_启动后3副本_postboot3_r.bin"
python -X utf8 tools/mlmood.py preflight
```

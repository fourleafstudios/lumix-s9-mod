# 第三方声明 / Third-Party Notices

本项目（`lumix-s9-mod`）为面向 Panasonic LUMIX DC-S9（MC8259 FW 0210）的独立研究与真机验证归档套件。

## 致谢与方法论参考

- **[LoredCast/lightbulb](https://github.com/LoredCast/lightbulb)**（LUMIX S5 II / MC8223 研究）：本项目在 ISP 0% NR 完整 11 阶段链路（B25）、APS-C C4K 硬编码裁切定位、P09 VCL 尺寸分派开关与 RTOS 内存菜单表解锁思路（B23）上参考了其公开技术研究方法论；全部 DC-S9 FW 0210 的地址映射、指令字节、传感器驱动 ID（S9 相对 S5 II 偏移 +1）及实测工具均为针对 DC-S9 独立逆向分析、反汇编核验与真机实测所得。
- **s5-unlocker** 等社区公开 LUMIX 固件研究工作：参考了服务模式与 RAM 控制台通信思路。

## 运行与开发依赖

- **Python 3.9+ 标准库**：全部真机注入、查询、复原功能均仅依赖 Python 标准库（Windows 串口与 USB 访问通过 `ctypes` 直接调用系统 Win32 API）。
- **capstone** (BSD-3-Clause)：可选，仅用于离线反汇编校验（`selftest`）。
- **numpy / Pillow / scipy / opencv-python / ffmpeg**：可选，仅用于 `tools/analysis/` 下的成片噪声与视场几何量化验收脚本。

## 版权与免责声明

- 本项目与 Panasonic Corporation 无任何隶属、授权或赞助关系。
- 本仓库**不包含、不分发任何厂商固件镜像或受版权保护的二进制文件**。离线校验所需固件分区由设备所有者从自有设备的官方固件包自行提取。
- 所有功能均为 **100% RAM-only**，不写入 Flash / eMMC / EEPROM；仅限设备所有者在自有设备上出于研究与学习目的使用，使用者自行承担一切风险。

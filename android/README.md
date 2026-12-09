# S9 Mod · Android APK

把 `dist_web/index.html` 打进 assets 用 WebView 跑，另配一层**原生 USB host 桥**，
让整套激活流程在手机上不再走 Chrome 的 WebUSB / WebSerial。

## 为什么要有这个 app

安卓 Chrome 的 WebUSB 走的是 oauth 设备权限：每次插入 OTG、每次重启 Chrome、
甚至有时只是切一次前后台，都要重新授权一次；而"$"允许一次"$"的勾选框在部分
机型上根本不出现。对着一台要反复插拔的相机做十几次 RAM 写入，这条路不可用。

这个 app 干的事就是把这层权限问题搬到应用自己身上：

- `android:launchMode="singleTask"` + `USB_DEVICE_ATTACHED` intent-filter：
  插上相机时**直接唤起本 app**，不经过系统选择器；
- USB host 权限由 app 自己的 `PendingIntent` 申请，勾一次"始终允许"就永久记住；
- CDC-ACM 串口直接走 Android `UsbDeviceConnection` 的 bulk transfer，
  `SET_LINE_CODING`(115200 8N1) 与 `SET_CONTROL_LINE_STATE`(DTR/RTS) 由 Java 侧
  在 `openDevice` 里就置好 —— 桌面版页面里那句"必须显式拉 DTR+RTS，否则相机
  静默不吐字节"的坑，在这里被物理消除。

页面本身**一行业务逻辑都没改**：`assets/native_serial.js` 在页面加载时把
`navigator.serial` 换成一个由 Java 桥驱动的实现，`_app.js` 里
`nativeSerialAvailable()` 认出它就走 `native-serial` 通路。桌面浏览器没有
`window.NativeUsb` 时，这个 shim 一句都不执行，行为与改造前完全一致。

## 构建

```bash
# 1) 同步网页产物（唯一真源是 dist_web/index.html）
python android/sync_assets.py

# 2) 构建（Windows 上必须用 .bat 入口：MSYS 会把 -javaagent 的路径搞坏）
cd android && cmd.exe /c "D:\\DSH\\work\\lumix-s9-mod\\android\\_build.bat"
```

产物：`android/S9Mod/app/build/outputs/apk/release/app-release.apk`

工具链固定在本地，不依赖外网下载：
`JAVA_HOME=D:/DSH/android-tools/jdk-21.0.13`、`ANDROID_HOME=D:/DSH/android-sdk`、
`GRADLE_USER_HOME=C:/Users/无界15X/.gradle`（gradle-8.9 已缓存）。
JDK 17 在这个环境里会报 `agent library failed to init: instrument`
（`gradle` 脚本的 `-$APP_HOME/lib/agents/...` 路径被 MSYS 吃掉），换 JDK 21 + `.bat` 入口即可。

## 安装与使用

```bash
adb install -r android/S9Mod-release.apk
```

1. 手机装好后，用 OTG 线接相机（相机先切到 U 盘模式或串口模式）。
2. 系统会弹"是否允许 S9 Mod 访问 USB 设备"→ 勾"始终允许"。
3. 之后的流程和网页版一模一样：第 1 步只读校验（看机型是不是 `DSCD641`），
   第 2/3 步下发。机型闸门照旧生效，未校验或机型不符时安装按钮是灰的。

返回键只把页面滚回顶部，不退出 —— 免得误触把正在跑的写入打断。

## 与网页版的分工

| 场景 | 用什么 |
| --- | --- |
| 电脑上接相机 | 网页版（`启动网页激活器.bat`，Chromium 的 WebSerial 通路，最稳） |
| 手机上接相机 | **这个 APK**（原生 USB host，无授权干扰） |
| 只想看日志 | 两者都行，日志区内容一致 |

## 已知坑（已在代码里修掉，别改回去）

- **API 33+ 注册广播接收器必须带 exported 标志**。`registerReceiver(receiver, filter)` 在
  targetSdk 34 上直接抛 `java.lang.SecurityException: One of RECEIVER_EXPORTED or
  RECEIVER_NOT_EXPORTED should be specified`，表现就是"点开闪退"。桌面上看不出来，
  因为只在真机/新系统上触发。代码走 `registerPermissionReceiver()`，`SDK_INT >= 33`
  时传 `RECEIVER_NOT_EXPORTED`（0x4）。`ACTION_USB_PERMISSION` 是我们自己
  `setPackage` 发到自己的，绝不能 EXPORTED。
- **启动异常必须可视**。`onCreate` 整体包在 try/catch 里，失败时把异常栈画到屏幕并写
  `crash.log`，不让用户只能看到"闪退"两个字。
- **gradle 构建只能用 .bat 入口**。MSYS 的 `ops_bash` 里跑 `cmd.exe /c xxx.bat` 会把
  输出吞掉（`BUILD SUCCESSFUL` 都不显示、退出码恒 0），必须用 `tools.ops_bash`（直连
  cmd 的那条）才能看到真实日志。

## 排障

- **"没识别到相机"**：相机不在 U 盘/串口模式；或线是纯充电线；或该设备已被别的
  app claim 住（微信/相册同步之类），先强行停止再插。
- **写入正常但读回全空**：`/sdcard/Android/data/io.wlxz.s9mod/files/serial.log`
  记了每次 TX/RX 与 DTR/RTS 的调用结果，先看这个再怀疑代码。
- **机型读到空串**：说明 0x02 应答换了结构，日志里 `model raw:` 会打印 16 字节原始值，
  拿这个值去对比 `_app.js:851` 的 `slice(p04, 4, 11)`。

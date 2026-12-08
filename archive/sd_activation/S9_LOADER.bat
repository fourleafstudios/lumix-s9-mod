@echo off
setlocal EnableDelayedExpansion
chcp 65001 >nul 2>&1
title DC-S9 补丁加载器
cd /d "%~dp0"

set "ROOT=%~dp0"
if exist "%ROOT%tools\mls9txt.py" goto :root_ok
echo.
echo   找不到 tools\mls9txt.py
echo   请把本脚本放在 lumix-s9-mod 仓库根目录下运行。
echo.
pause
exit /b 1
:root_ok

set "PY="
for %%C in (py python python3) do (
  if not defined PY (
    %%C -c "import sys" >nul 2>&1 && set "PY=%%C"
  )
)
if not defined PY (
  echo.
  echo   没找到 Python。装一个 3.9+ 再来：
  echo     https://www.python.org/downloads/windows/
  echo   安装时勾选 "Add python.exe to PATH"。
  echo.
  pause
  exit /b 1
)

set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"

:MENU
cls
echo.
echo   ============================================================
echo     DC-S9 补丁加载器   FW 0210
echo   ============================================================
echo.
echo     当前 Python: %PY%
echo     仓库目录   : %ROOT%
echo.
echo   ---- 第一步 每次开机都要做 ---------------------------------
echo.
echo     [1]  进入服务模式并打开串口
echo          (会提示你关机后按住 回放+AF-ON+下方向 再开机)
echo.
echo     [0]  只检查串口是否已经在了
echo.
echo   ---- 第二步 下发补丁 ---------------------------------------
echo.
echo     [2]  装日常包   ProRes + All-Intra + 0 降噪   (~60 秒)
echo     [3]  只装菜单表 (ProRes / All-Intra 菜单项)   (~45 秒)
echo     [4]  装单个拍摄模式
echo     [5]  上传文件到相机 SD 卡
echo     [6]  手动跑卡上的脚本
echo.
echo   ---- 第三步 核对 -------------------------------------------
echo.
echo     [7]  核对补丁是否生效
echo     [8]  生成全部产物 (build --all)
echo.
echo     [9]  打开使用说明
echo     [Q]  退出
echo.
set "CH="
set /p "CH=  选择: "

if /i "%CH%"=="1" goto :SERVICE
if /i "%CH%"=="0" goto :PORTS
if /i "%CH%"=="2" goto :DAILY
if /i "%CH%"=="3" goto :MENUONLY
if /i "%CH%"=="4" goto :ONEMODE
if /i "%CH%"=="5" goto :PUSH
if /i "%CH%"=="6" goto :RUNFILE
if /i "%CH%"=="7" goto :STATUS
if /i "%CH%"=="8" goto :BUILDALL
if /i "%CH%"=="9" goto :DOCS
if /i "%CH%"=="Q" exit /b 0
goto :MENU

:SERVICE
cls
echo.
echo   把相机准备好：
echo.
echo     1. 相机处于【关机】状态
echo     2. 同时按住  回放键 + AF-ON + 下方向键  不要松
echo     3. 拨电源开机，继续按住直到电脑响一声
echo     4. 设备管理器里应出现 04DA:2370
echo.
echo   准备好了按任意键开始写 9340=1 ...
pause >nul
"%PY%" "tools\mlservice.py" enable-console --confirm
echo.
echo   现在【拔掉再插回 USB 线】，然后回车。
pause >nul
echo.
echo   查找串口 ...
"%PY%" -c "import sys;sys.path.insert(0,'tools');import mlconsole;ps=mlconsole.list_ports();print('  找到:',ps) if ps else print('  没找到串口 —— 重做一遍服务模式步骤')"
echo.
pause
goto :MENU

:PORTS
cls
"%PY%" -c "import sys;sys.path.insert(0,'tools');import mlconsole;ps=mlconsole.list_ports();[print('  ',p) for p in ps] or print('  没有串口')"
echo.
pause
goto :MENU

:DAILY
cls
echo   生成日常包 ...
"%PY%" "tools\mls9txt.py" build --preset daily
echo.
echo   ---- 现在下发 ----
"%PY%" "tools\mls9txt.py" run --file S9AUTO.TXT --wait 80
echo.
echo   完成。请【拔掉 USB 线】，然后进菜单看效果。
echo   菜单没变化就切一次 PAL/NTSC 或切一次录制格式。
echo.
pause
goto :MENU

:MENUONLY
cls
"%PY%" "tools\mls9txt.py" build --preset menu
echo.
"%PY%" "tools\mls9txt.py" push --files S9_MENU.TXT
"%PY%" "tools\mls9txt.py" run  --file S9_MENU.TXT --wait 50
echo.
pause
goto :MENU

:ONEMODE
cls
"%PY%" "tools\mls9txt.py" list
echo.
set "MK="
set /p "MK=  输入模式键名 (例如 cs6k_25p): "
if "%MK%"=="" goto :MENU
cls
"%PY%" "tools\mls9txt.py" build --mode %MK%
echo.
set "MUP="
for /f "delims=" %%K in ('""%PY%" -c "print('%MK%'.upper())""') do set "MUP=%%K"
set "FILE=S9_%MUP%.TXT"
echo   下发 %FILE% ...
"%PY%" "tools\mls9txt.py" push --files %FILE%
"%PY%" "tools\mls9txt.py" run  --file %FILE% --wait 45
echo.
echo   装完记得：菜单选 10-bit HEVC 4:2:0，切到别的画质再切回目标档。
echo.
pause
goto :MENU

:PUSH
cls
set "PF="
set /p "PF=  要上传的文件名 (默认 S9AUTO.TXT): "
if "%PF%"=="" set "PF=S9AUTO.TXT"
"%PY%" "tools\mls9txt.py" push --files %PF%
echo.
pause
goto :MENU

:RUNFILE
cls
set "RF="
set /p "RF=  卡上的脚本名 (默认 S9AUTO.TXT): "
if "%RF%"=="" set "RF=S9AUTO.TXT"
set "RW="
set /p "RW=  静置秒数 (默认 80): "
if "%RW%"=="" set "RW=80"
"%PY%" "tools\mls9txt.py" run --file %RF% --wait %RW%
echo.
pause
goto :MENU

:STATUS
cls
"%PY%" "tools\mlunlock_s9.py" status
echo.
pause
goto :MENU

:BUILDALL
cls
"%PY%" "tools\mls9txt.py" build --all
echo.
"%PY%" "tools\mls9txt.py" verify
echo.
pause
goto :MENU

:DOCS
start "" "docs\07_快速上手.md"
goto :MENU

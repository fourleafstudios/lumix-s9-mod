@echo off
setlocal EnableDelayedExpansion
chcp 65001 >nul
cd /d "%~dp0\..\.."
set PY=python -X utf8

title DC-S9 / MC8259 - 直连注入(batch)

:menu
cls
echo ==========================================================
echo   DC-S9  FW 0210  直连注入 + 校验  ^(不经 SD 卡^)
echo   ---- 不含 SD 激活 ----
echo ==========================================================
echo.
echo   0. 查串口 / 相机身份
echo.
echo   1. 日常包        ProRes + All-Intra + 0 降噪  ^(316 条写，~48 秒^)
echo   2. 仅菜单表      ProRes / All-Intra 菜单项    ^(282 条写，~43 秒^)
echo   3. 仅降噪/锐化   0 降噪 + 0 锐化，28 站点     ^(28 条写，~4 秒^)
echo   4. 仅门槛        ProRes / All-Intra 门槛+格式槽 ^(6 条写，~1 秒^)
echo.
echo   5. 单档模式      15 档之一 ^(3kog_2976 / cs4k_240 / ...^)
echo   6. 状态核对      读全部站点，标 PATCHED / STOCK / OTHER
echo   7. 还原全部      先 fw qword 逆序，再降噪站点
echo.
echo   S. 离线自检      selftest ^(不连相机^)
echo   L. 列出包与档位
echo   G. 说明文档
echo.
echo   Q. 退出
echo.
set "ch="
set /p ch=请选择: 

if /i "%ch%"=="0" goto port
if /i "%ch%"=="1" goto daily
if /i "%ch%"=="2" goto menuonly
if /i "%ch%"=="3" goto nr0
if /i "%ch%"=="4" goto gates
if /i "%ch%"=="5" goto onemode
if /i "%ch%"=="6" goto status
if /i "%ch%"=="7" goto restore
if /i "%ch%"=="s" goto selftest
if /i "%ch%"=="l" goto listall
if /i "%ch%"=="g" goto docs
if /i "%ch%"=="q" exit /b 0
goto menu

:port
cls
%PY% tools\s9direct.py status
echo.
pause
goto menu

:daily
cls
echo 日常包：ProRes + All-Intra + 0 降噪
echo 写入期间相机会锁在 PC 连接态，属正常。
echo.
%PY% tools\s9direct.py install --pack daily
echo.
pause
goto menu

:menuonly
cls
echo 仅菜单表：ProRes / All-Intra 菜单项
echo.
%PY% tools\s9direct.py install --pack menu
echo.
pause
goto menu

:nr0
cls
echo 仅降噪 / 锐化：28 站点全部归 0
echo.
%PY% tools\s9direct.py install --pack nr0
echo.
pause
goto menu

:gates
cls
echo 仅门槛：ProRes / All-Intra 门槛 + 格式槽
echo.
%PY% tools\s9direct.py install --pack gates
echo.
pause
goto menu

:onemode
cls
%PY% tools\s9direct.py list
echo.
set "mk="
set /p mk=输入档位名（直接回车返回）:
if "%mk%"=="" goto menu
%PY% tools\s9direct.py mode %mk%
echo.
pause
goto menu

:status
cls
%PY% tools\s9direct.py status
echo.
pause
goto menu

:restore
cls
echo 还原全部站点到原厂值。这会清掉 ProRes / All-Intra / 0 降噪。
set "ok="
set /p ok=确认？输入 y 继续:
if /i not "%ok%"=="y" goto menu
%PY% tools\s9direct.py restore --feature all
echo.
pause
goto menu

:selftest
cls
%PY% tools\s9direct.py selftest
echo.
pause
goto menu

:listall
cls
%PY% tools\s9direct.py list
echo.
pause
goto menu

:docs
start "" docs\07_快速上手.md
goto menu

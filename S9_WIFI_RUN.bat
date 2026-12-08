@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 ( echo [X] 未找到 python & pause & exit /b 1 )

echo ============================================================
echo   DC-S9 TrackF  Wi-Fi 本地直连 (手动输入设备 / 完事自动切回)
echo ============================================================
echo.

echo [1/5] 记录当前 Wi-Fi (用于结束后恢复上网) ...
python -X utf8 tools\mlphoto_wifi.py capture

:ASK_SSID
set "SSID="
set /p "SSID=请输入相机 Wi-Fi 名称(SSID, 必填): "
if "%SSID%"=="" ( echo   必须输入。 & goto ASK_SSID )

set "KEY="
set /p "KEY=相机 Wi-Fi 密码(无密码直接回车): "

set "IP="
set /p "IP=相机 IP(直接回车用默认 192.168.54.1): "
if "%IP%"=="" set "IP=192.168.54.1"

set "FEAT="
set /p "FEAT=注入配方(回车=hrs_composite; 只自检填 none): "
if "%FEAT%"=="" set "FEAT=hrs_composite"

echo.
echo [2/5] 连接相机 Wi-Fi "%SSID%" ...
if "%KEY%"=="" (
  python -X utf8 tools\mlphoto_wifi.py connect "%SSID%"
) else (
  python -X utf8 tools\mlphoto_wifi.py connect "%SSID%" --key "%KEY%"
)

echo.
echo [3/5] 等待相机端点 %IP% ...
python -X utf8 tools\mlphoto_wifi.py wait --ip "%IP%"

echo.
echo [4/5] 连通自检 ...
python -X utf8 tools\mlphoto_wifi.py preflight

if /i not "%FEAT%"=="none" (
  echo.
  echo [4b ] 注入配方 %FEAT% ...
  python -X utf8 tools\mlphoto_wifi.py inject %FEAT% --ip "%IP%"
)

echo.
echo [5/5] 收尾: 切回原 Wi-Fi 恢复上网 ...
python -X utf8 tools\mlphoto_wifi.py restore

echo.
echo 完成。若仍断网, 手动点右下角 Wi-Fi 连回家用网络。
pause

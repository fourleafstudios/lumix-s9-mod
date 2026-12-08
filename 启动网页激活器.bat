@echo off
chcp 65001 >nul 2>&1
setlocal EnableDelayedExpansion
title LUMIX DC-S9 网页激活器 · 本地启动器
cd /d "%~dp0"

echo.
echo  ============================================================
echo    LUMIX DC-S9 (FW 0210)  ProRes 422 / 原生菜单  网页激活器
echo  ============================================================
echo.
echo   这个窗口必须保持打开。关掉它，网页里的按钮就全部失效。
echo.

set "PORT=8731"
set "PY="
for %%P in (py python python3) do (
  if not defined PY (
    where %%P >nul 2>&1 && set "PY=%%P"
  )
)

if defined PY (
  echo  [1/3] 找到 Python: !PY!
  set "PYTHONUTF8=1"
  set "PYTHONIOENCODING=utf-8"
) else (
  echo  [1/3] 没找到 Python —— 改用内置 http 服务兜底（功能完全一样）
)

rem ---- 端口占用检测 ----
set "BUSY="
for /f "tokens=*" %%L in ('netstat -ano ^| findstr /c:":%PORT% " ^| findstr /c:"LISTENING"') do set "BUSY=1"
if defined BUSY (
  echo  [2/3] 端口 %PORT% 已被占用，尝试复用
) else (
  echo  [2/3] 端口 %PORT% 空闲
)

rem ---- 起服务 ----
set "SCHEME=http"
if defined PY (
  echo  [3/3] 启动本地服务 http://127.0.0.1:%PORT%/
  start "S9-WEB-SERVER" /min cmd /c "cd /d \"%~dp0dist_web\" && !PY! -m http.server %PORT% --bind 127.0.0.1"
) else (
  echo  [3/3] 用 PowerShell 起本地服务 http://127.0.0.1:%PORT%/
  start "S9-WEB-SERVER" /min powershell -NoProfile -WindowStyle Hidden -Command "$l=New-Object Net.HttpListener;$l.Prefixes.Add('http://127.0.0.1:%PORT%/');$l.Start();$r='%~dp0dist_web';while($l.IsListening){$c=$l.GetContext();$p=$c.Request.Url.LocalPath.TrimStart('/');if($p -eq ''){$p='index.html'};$f=Join-Path $r $p;if(Test-Path $f){$b=[IO.File]::ReadAllBytes($f);$c.Response.ContentType=if($p -match '\.js$'){'application/javascript'}elseif($p -match '\.css$'){'text/css'}else{'text/html; charset=utf-8'};$c.Response.OutputStream.Write($b,0,$b.Length)}else{$c.Response.StatusCode=404};$c.Response.Close()}"
)

echo.
echo  等待服务就绪 ...
rem ---- 轮询端口，直到真的能连上（最多 12 秒），避免浏览器抢在服务前面打开 ----
set "READY="
for /l %%I in (1,1,12) do (
  if not defined READY (
    powershell -NoProfile -Command "try{$c=New-Object Net.Sockets.TcpClient;$c.Connect('127.0.0.1',%PORT%);$c.Close();exit 0}catch{exit 1}" >nul 2>&1
    if not errorlevel 1 set "READY=1"
    if not defined READY timeout /t 1 /nobreak >nul
  )
)
if defined READY (echo  服务已就绪) else (echo  ！服务没起来 —— 请检查是否被杀软拦截，或换一个端口重试)

rem ---- 打开浏览器（优先 Chrome / Edge，都要求 Chromium 内核才有 WebUSB+WebSerial）----
set "URL=http://127.0.0.1:%PORT%/"
set "BROWSER="
for %%B in (
  "%ProgramFiles%\Google\Chrome\Application\chrome.exe"
  "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"
  "%LocalAppData%\Google\Chrome\Application\chrome.exe"
  "%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"
  "%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"
) do (
  if not defined BROWSER if exist %%B set "BROWSER=%%~B"
)

if defined BROWSER (
  echo  用 %%BROWSER%% 打开页面
  start "" "!BROWSER!" --new-window "%URL%"
) else (
  echo  没找到 Chrome / Edge，用系统默认浏览器打开
  echo  ！！注意：只有 Chrome / Edge 这类 Chromium 浏览器才支持 WebUSB 与 WebSerial。
  start "" "%URL%"
)

echo.
echo  ------------------------------------------------------------
echo   页面已打开：%URL%
echo   关掉本窗口 = 停掉本地服务。
echo  ------------------------------------------------------------
echo.
echo  按任意键关闭本窗口（服务同时停止）...
pause >nul

rem ---- 收尾：杀掉本机在本端口起的那个服务进程 ----
for /f "tokens=5" %%P in ('netstat -ano ^| findstr /c:":%PORT% " ^| findstr /c:"LISTENING"') do (
  taskkill /f /pid %%P >nul 2>&1
)
endlocal
exit /b 0

@echo off
chcp 65001 > nul
set JAVA_HOME=D:\DSH\android-tools\jdk-21.0.13
set ANDROID_HOME=D:\DSH\android-sdk
set ANDROID_SDK_ROOT=D:\DSH\android-sdk
set GRADLE_USER_HOME=C:\Users\无界15X\.gradle
cd /d D:\DSH\work\lumix-s9-mod\android\S9Mod
call "C:\Users\无界15X\.gradle\wrapper\dists\gradle-8.9-bin\78qddjpeqn5v6yec3xb8kv9ca\gradle-8.9\bin\gradle.bat" assembleRelease --console=plain --no-daemon
if errorlevel 1 goto fail
copy /Y app\build\outputs\apk\chrome\release\app-chrome-release.apk ..\S9Mod-release-chrome.apk > nul
copy /Y app\build\outputs\apk\system\release\app-system-release.apk ..\S9Mod-release.apk > nul
echo FLAVORS=chrome,system OK
echo EXIT=0
exit /b 0
:fail
echo BUILD FAILED
echo EXIT=%ERRORLEVEL%
exit /b 1
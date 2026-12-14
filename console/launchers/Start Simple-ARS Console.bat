@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title Simple-ARS Console

echo Simple-ARS Console / Simple-ARS 主控台
echo.

set "UV=uv"
where uv >nul 2>nul
if not errorlevel 1 goto run
set "UV=%USERPROFILE%\.local\bin\uv.exe"
if exist "%UV%" goto run

echo Installing uv for this user. This happens only once and needs the internet.
echo 正在為這個使用者安裝 uv。只有第一次需要，而且要連上網路。
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
if exist "%UV%" goto run
echo.
echo uv could not be installed. Check the internet connection, then start again.
echo 無法安裝 uv。請檢查網路連線，再重新啟動。
pause
exit /b 1

:run
echo Starting the console. The first start installs Python and the packages and takes a few minutes.
echo 正在啟動主控台。第一次啟動會安裝 Python 和套件，需要幾分鐘。
echo.
"%UV%" run --project app/console simple-ars-console
if errorlevel 1 goto failed
exit /b 0

:failed
echo.
echo The console stopped with an error. Read the messages above, then press any key to close this window.
echo 主控台因錯誤而停止。請看上面的訊息，再按任意鍵關閉這個視窗。
pause >nul
exit /b 1

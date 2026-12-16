@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title Simple-ARS Console

rem Messages follow the Windows display language: any Chinese setting shows Traditional Chinese, anything else English.
set "UILANG="
for /f "usebackq delims=" %%L in (`powershell -NoProfile -Command "(Get-UICulture).Name" 2^>nul`) do set "UILANG=%%L"
set "SIMPLE_ARS_CONSOLE_LANG=en"
set "M_TITLE=Simple-ARS Console"
set "M_INSTALL=Installing uv for this user. This happens only once and needs the internet."
set "M_NO_UV=uv could not be installed. Check the internet connection, then start again."
set "M_START=Starting the console. The first start installs Python and the packages and takes a few minutes."
set "M_FAILED=The console stopped with an error. Read the messages above, then press any key to close this window."
if /i not "%UILANG:~0,2%"=="zh" goto messages_ready
set "SIMPLE_ARS_CONSOLE_LANG=zh-TW"
set "M_TITLE=Simple-ARS 主控台"
set "M_INSTALL=正在為這個使用者安裝 uv。只有第一次需要，而且要連上網路。"
set "M_NO_UV=無法安裝 uv。請檢查網路連線，再重新啟動。"
set "M_START=正在啟動主控台。第一次啟動會安裝 Python 和套件，需要幾分鐘。"
set "M_FAILED=主控台因錯誤而停止。請看上面的訊息，再按任意鍵關閉這個視窗。"
:messages_ready

echo %M_TITLE%
echo.

set "UV=uv"
where uv >nul 2>nul
if not errorlevel 1 goto run
set "UV=%USERPROFILE%\.local\bin\uv.exe"
if exist "%UV%" goto run

echo %M_INSTALL%
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
if exist "%UV%" goto run
echo.
echo %M_NO_UV%
pause
exit /b 1

:run
rem Offices, schools and some antivirus programs inspect HTTPS with their own certificate that only Windows knows about; let uv trust the Windows certificate store.
set "UV_SYSTEM_CERTS=1"
echo %M_START%
echo.
"%UV%" run --project app/console simple-ars-console
if errorlevel 1 goto failed
exit /b 0

:failed
echo.
echo %M_FAILED%
pause >nul
exit /b 1

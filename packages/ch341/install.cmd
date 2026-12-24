@echo off
rem BC Cloud: CH341 USB-serial (GPS device) driver 3.8.2023.02, silent install.
rem Adds the signed WCH driver to Windows; the GPS device picks it up when plugged in.
rem A .cmd file, so a PC whose policy blocks PowerShell scripts can run it too. Windows 10 before version 1607 has an
rem older pnputil that does not know /add-driver, so the older command is tried next.
setlocal
set "PNP=%SystemRoot%\System32\pnputil.exe"
if exist "%SystemRoot%\Sysnative\pnputil.exe" set "PNP=%SystemRoot%\Sysnative\pnputil.exe"
set "INF=%~dp0driver\CH341SER.INF"
echo ---- %DATE% %TIME%
ver
"%PNP%" /add-driver "%INF%" /install
set RC=%ERRORLEVEL%
echo pnputil /add-driver: %RC%
if "%RC%"=="3010" exit /b 3010
if "%RC%"=="0" goto done
rem 259 = no device is plugged in, or it already uses this driver
if "%RC%"=="259" goto done
"%PNP%" -i -a "%INF%"
set RC2=%ERRORLEVEL%
echo pnputil -i -a: %RC2%
if "%RC2%"=="3010" exit /b 3010
rem The older pnputil has no documented exit codes: what counts is that this version is in the driver store.
for /d %%D in ("%SystemRoot%\System32\DriverStore\FileRepository\ch341ser.inf_*") do findstr /m /c:"3.8.2023.02" "%%D\ch341ser.inf" >nul 2>&1 && goto done
echo The driver is not in Windows
exit /b %RC%
:done
"%PNP%" /scan-devices >nul 2>&1
exit /b 0

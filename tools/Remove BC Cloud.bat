@echo off
rem Takes BC Cloud off this PC. For the BC Cloud admin. The bank software and drivers it installed stay.
net session >nul 2>&1
if errorlevel 1 (
  if /i "%~1"=="/yes" exit /b 5
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)
if /i not "%~1"=="/yes" (
  choice /c YN /m "Remove BC Cloud from this PC"
  if errorlevel 2 exit /b
)
rem stop it first: a BC Cloud that is just starting would put its scheduled tasks back
taskkill /F /T /IM "BC Cloud.exe" >nul 2>&1
ping -n 3 127.0.0.1 >nul
for %%t in ("BC Cloud\Update check at login" "BC Cloud\Check every 10 minutes") do schtasks /Delete /F /TN %%t >nul 2>&1
taskkill /F /T /IM "BC Cloud.exe" >nul 2>&1
ping -n 4 127.0.0.1 >nul
icacls "%ProgramFiles%\BC Cloud" /reset /T /C /Q >nul
rd /s /q "%ProgramFiles%\BC Cloud"
for %%f in ("BC Cloud" "SBI Kiosk" "SBI BC Portal" "BC Cloud Website") do del "%PUBLIC%\Desktop\%%~f.lnk" 2>nul
rd /s /q "%ProgramData%\BC Cloud"
if exist "%ProgramFiles%\BC Cloud" (echo Could not remove everything. Restart the PC and run this again.) else (echo BC Cloud was removed.)
if /i not "%~1"=="/yes" pause

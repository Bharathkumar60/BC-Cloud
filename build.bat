@echo off
REM Build "dist\BC Cloud.exe" on Windows (Python 3.12+ installed).
python -m pip install --upgrade pyinstaller pillow
python -m PyInstaller --noconfirm BC_Cloud.spec
echo.
echo Built: dist\BC Cloud.exe
pause

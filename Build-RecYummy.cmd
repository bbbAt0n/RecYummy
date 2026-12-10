@echo off
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Build-RecYummy.ps1" %*
if errorlevel 1 (
    echo.
    echo Build failed. Check the message above.
    pause
    exit /b 1
)
echo.
pause

@echo off
setlocal
cd /d "%~dp0"
py -3 --version >nul 2>&1
if errorlevel 1 (
    python build.py
) else (
    py -3 build.py
)
if errorlevel 1 (
    echo.
    echo The build did not finish. Read the error above.
    pause
    exit /b 1
)
echo.
pause

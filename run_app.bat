@echo off
setlocal
if not exist "%~dp0run_app.vbs" (
    echo ERROR: run_app.vbs is missing.
    pause
    exit /b 1
)
start "" /b wscript.exe "%~dp0run_app.vbs"
exit /b 0

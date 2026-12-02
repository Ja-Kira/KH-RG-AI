@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

echo ==========================================
echo   FFmpeg Installer
echo ==========================================

where ffmpeg >nul 2>&1
if not errorlevel 1 goto already_installed

if exist "%LOCALAPPDATA%\Microsoft\WinGet\Links\ffmpeg.exe" goto already_installed
if exist "%ProgramData%\chocolatey\bin\ffmpeg.exe" goto already_installed

where winget >nul 2>&1
if not errorlevel 1 goto install_with_winget

where choco >nul 2>&1
if not errorlevel 1 goto install_with_choco

echo Could not find FFmpeg, winget, or Chocolatey.
echo Install App Installer from the Microsoft Store to get winget, then run this file again.
goto failed

:install_with_winget
echo Installing FFmpeg with winget...
winget install --id Gyan.FFmpeg --exact --accept-package-agreements --accept-source-agreements
if errorlevel 1 goto failed
set "PATH=%LOCALAPPDATA%\Microsoft\WinGet\Links;%PATH%"
goto verify

:install_with_choco
echo Installing FFmpeg with Chocolatey...
echo Chocolatey may ask for administrator permission.
choco install ffmpeg -y
if errorlevel 1 goto failed
set "PATH=%ProgramData%\chocolatey\bin;%PATH%"
goto verify

:already_installed
echo FFmpeg is already available.
goto success

:verify
where ffmpeg >nul 2>&1
if errorlevel 1 (
    echo Installation finished, but ffmpeg was not found in PATH.
    echo Close and reopen your terminal, then run this file again.
    goto failed
)

ffmpeg -version
if errorlevel 1 goto failed

:success
echo.
echo FFmpeg is ready. You can now run run_app.bat.
pause
exit /b 0

:failed
echo.
echo FFmpeg installation or verification failed.
pause
exit /b 1

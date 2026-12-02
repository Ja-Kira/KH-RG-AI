@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ==========================================
echo   SAMRAY REUNG - NEXUS STUDIO EDITION v31
echo ==========================================

if exist ".venv\Scripts\python.exe" (
    set "PY_CMD=.venv\Scripts\python.exe"
) else (
    set "PY_CMD=py"
)

%PY_CMD% -m pip install --upgrade pip
if errorlevel 1 goto failed
%PY_CMD% -m pip install -r requirements.txt
if errorlevel 1 goto failed
%PY_CMD% -m PyInstaller --noconfirm --clean SamrayReung.spec
if errorlevel 1 goto failed
if not exist "license_config.json" goto missing_config
copy /Y "license_config.json" "dist\license_config.json" >nul
if errorlevel 1 goto failed
if exist "dist\.env" (
    del /q "dist\.env"
    if exist "dist\.env" goto failed
)
echo.
echo Build complete!
echo Keep SamrayReung.exe and license_config.json together inside the dist folder.
echo Do not distribute your server-side .env or Gemini API key.
echo FFmpeg must be installed and available in PATH.
pause
exit /b 0
:missing_config
echo.
echo BUILD FAILED. license_config.json is missing.
pause
exit /b 1
:failed
echo.
echo BUILD FAILED. Please take a screenshot of this window and ask for help.
pause
exit /b 1

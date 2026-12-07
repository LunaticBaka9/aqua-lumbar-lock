@echo off
setlocal enabledelayedexpansion

cd /d "%~dp0\.."
set "ROOT_DIR=%CD%"
set "MODE=--onedir"
if /i "%~1"=="--onefile" set "MODE=--onefile"

echo [1/4] Checking Python environment...
set "PY_CMD="
if exist "%ROOT_DIR%\.venv\Scripts\python.exe" (
    set "PY_CMD=%ROOT_DIR%\.venv\Scripts\python.exe"
) else (
    where py >nul 2>nul
    if !errorlevel! equ 0 (
        set "PY_CMD=py -3"
    ) else (
        where python >nul 2>nul
        if !errorlevel! equ 0 set "PY_CMD=python"
    )
)

if "%PY_CMD%"=="" (
    echo [ERROR] Python 3.10+ not found. Please install Python from https://www.python.org/
    pause
    exit /b 1
)

echo [2/4] Ensuring PySide6 and PyInstaller in .venv...
if not exist "%ROOT_DIR%\.venv\Scripts\python.exe" (
    %PY_CMD% -m venv "%ROOT_DIR%\.venv"
    if errorlevel 1 exit /b 1
)
set "VENV_PY=%ROOT_DIR%\.venv\Scripts\python.exe"

"%VENV_PY%" -c "import PySide6, PyInstaller" >nul 2>nul
if errorlevel 1 (
    "%VENV_PY%" -m pip install --upgrade pip
    "%VENV_PY%" -m pip install -r "%ROOT_DIR%\requirements.txt" pyinstaller
    if errorlevel 1 exit /b 1
)

echo [3/4] Building AquaLumbarLock.exe (%MODE%)...
if exist "%ROOT_DIR%\build" rmdir /s /q "%ROOT_DIR%\build"
if "%MODE%"=="--onefile" (
    if exist "%ROOT_DIR%\dist\AquaLumbarLock.exe" del /f /q "%ROOT_DIR%\dist\AquaLumbarLock.exe"
) else (
    if exist "%ROOT_DIR%\dist\AquaLumbarLock" rmdir /s /q "%ROOT_DIR%\dist\AquaLumbarLock"
)

"%VENV_PY%" -m PyInstaller ^
    --noconfirm ^
    --clean ^
    %MODE% ^
    --windowed ^
    --name AquaLumbarLock ^
    --distpath "%ROOT_DIR%\dist" ^
    --workpath "%ROOT_DIR%\build" ^
    --specpath "%ROOT_DIR%\build" ^
    --add-data "%ROOT_DIR%\qml;qml" ^
    --hidden-import PySide6.QtMultimedia ^
    --hidden-import PySide6.QtQuick ^
    --hidden-import PySide6.QtQuick3D ^
    --hidden-import PySide6.QtQml ^
    --hidden-import PySide6.QtWidgets ^
    --hidden-import PySide6.QtNetwork ^
    "%ROOT_DIR%\main.py"

if errorlevel 1 (
    echo [ERROR] PyInstaller build failed.
    pause
    exit /b 1
)

echo [4/4] Copying external assets...
if "%MODE%"=="--onefile" (
    set "OUT_DIR=%ROOT_DIR%\dist"
    set "EXE_PATH=%ROOT_DIR%\dist\AquaLumbarLock.exe"
) else (
    set "OUT_DIR=%ROOT_DIR%\dist\AquaLumbarLock"
    set "EXE_PATH=%ROOT_DIR%\dist\AquaLumbarLock\AquaLumbarLock.exe"
)

copy /y "%ROOT_DIR%\README.md" "%OUT_DIR%\" >nul
copy /y "%ROOT_DIR%\requirements.txt" "%OUT_DIR%\" >nul
if exist "%ROOT_DIR%\aquarium.mp4" copy /y "%ROOT_DIR%\aquarium.mp4" "%OUT_DIR%\" >nul
if exist "%ROOT_DIR%\chime.wav" copy /y "%ROOT_DIR%\chime.wav" "%OUT_DIR%\" >nul

echo.
echo [DONE] Windows executable is ready:
echo   "%EXE_PATH%"
pause

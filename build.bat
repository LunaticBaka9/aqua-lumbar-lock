@echo off
setlocal enabledelayedexpansion

cd /d "%~dp0"
set "ROOT_DIR=%CD%"
set "MODE=--onefile"
if /i "%~1"=="--onedir" set "MODE=--onedir"

echo [1/4] Locating Python environment...
set "PY_EXE="
set "PY_ARGS="
if defined VIRTUAL_ENV (
    if exist "%VIRTUAL_ENV%\Scripts\python.exe" set "PY_EXE=%VIRTUAL_ENV%\Scripts\python.exe"
)
if "%PY_EXE%"=="" (
    if exist "%ROOT_DIR%\.venv\Scripts\python.exe" set "PY_EXE=%ROOT_DIR%\.venv\Scripts\python.exe"
)
if "%PY_EXE%"=="" (
    where python >nul 2>nul
    if !errorlevel! equ 0 (
        set "PY_EXE=python"
    ) else (
        where py >nul 2>nul
        if !errorlevel! equ 0 (
            set "PY_EXE=py"
            set "PY_ARGS=-3"
        )
    )
)

if "%PY_EXE%"=="" (
    echo [ERROR] Python 3.10+ not found. Please activate your .venv or install Python.
    exit /b 1
)
echo Using Python: "%PY_EXE%" %PY_ARGS%

echo [2/4] Verifying PySide6 and PyInstaller...
"%PY_EXE%" %PY_ARGS% -c "import PySide6, PyInstaller" >nul 2>nul
if errorlevel 1 (
    echo [ERROR] PySide6 or PyInstaller is missing in the selected Python environment.
    echo Run the following command and retry:
    echo   "%PY_EXE%" %PY_ARGS% -m pip install -r requirements.txt pyinstaller
    exit /b 1
)

echo [3/4] Packaging AquaLumbarLock.exe (%MODE%)...
if exist "%ROOT_DIR%\build" rmdir /s /q "%ROOT_DIR%\build"
if "%MODE%"=="--onefile" (
    if exist "%ROOT_DIR%\dist\AquaLumbarLock.exe" del /f /q "%ROOT_DIR%\dist\AquaLumbarLock.exe"
) else (
    if exist "%ROOT_DIR%\dist\AquaLumbarLock" rmdir /s /q "%ROOT_DIR%\dist\AquaLumbarLock"
)

"%PY_EXE%" %PY_ARGS% -m PyInstaller ^
    --noconfirm ^
    --clean ^
    %MODE% ^
    --windowed ^
    --name AquaLumbarLock ^
    --distpath "%ROOT_DIR%\dist" ^
    --workpath "%ROOT_DIR%\build" ^
    --specpath "%ROOT_DIR%\build" ^
    --add-data "qml;qml" ^
    --hidden-import PySide6.QtMultimedia ^
    --hidden-import PySide6.QtQuick ^
    --hidden-import PySide6.QtQuick3D ^
    --hidden-import PySide6.QtQml ^
    --hidden-import PySide6.QtWidgets ^
    --hidden-import PySide6.QtNetwork ^
    main.py

if errorlevel 1 (
    echo [ERROR] PyInstaller build failed.
    exit /b 1
)

echo [4/4] Copying external assets (aquarium.mp4 stays outside the executable)...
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
echo [DONE] Output ready:
echo   "%EXE_PATH%"
echo Place or replace aquarium.mp4 next to the .exe at any time.

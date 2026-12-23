@echo off
setlocal enabledelayedexpansion

cd /d "%~dp0"
set "ROOT_DIR=%CD%"
set "MODE=--onedir"
if /i "%~1"=="--onefile" set "MODE=--onefile"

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

echo [2/4] Verifying PySide6, Pillow, numpy, and PyInstaller...
"%PY_EXE%" %PY_ARGS% -c "import PySide6, PySide6.QtQuick3D, PIL, numpy, PyInstaller" >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Required packages missing in the selected Python environment.
    echo Run the following command and retry:
    echo   "%PY_EXE%" %PY_ARGS% -m pip install -r requirements.txt pyinstaller
    exit /b 1
)

echo [3/4] Packaging AquaLumbarLock (%MODE%)...
if exist "%ROOT_DIR%\build" rmdir /s /q "%ROOT_DIR%\build"
if "%MODE%"=="--onefile" (
    if exist "%ROOT_DIR%\dist\AquaLumbarLock.exe" del /f /q "%ROOT_DIR%\dist\AquaLumbarLock.exe"
) else (
    if exist "%ROOT_DIR%\dist\AquaLumbarLock" rmdir /s /q "%ROOT_DIR%\dist\AquaLumbarLock"
)

set "ICON_ARG="
if exist "%ROOT_DIR%\assets\icon.ico" set "ICON_ARG=--icon assets\icon.ico"

set "QML_SRC="
for /f "usebackq delims=" %%i in (`"%PY_EXE%" %PY_ARGS% -c "import PySide6, pathlib; p=pathlib.Path(PySide6.__file__).parent; c=p/'qml' if (p/'qml').is_dir() else p/'Qt'/'qml'; print(c)"`) do set "QML_SRC=%%i"
set "QML_DST=PySide6/qml"
if /i not "%QML_SRC:Qt\qml=%"=="%QML_SRC%" set "QML_DST=PySide6/Qt/qml"

"%PY_EXE%" %PY_ARGS% -m PyInstaller ^
    --noconfirm ^
    --clean ^
    %MODE% ^
    --windowed ^
    --name AquaLumbarLock ^
    %ICON_ARG% ^
    --distpath "%ROOT_DIR%\dist" ^
    --workpath "%ROOT_DIR%\build" ^
    --specpath "%ROOT_DIR%\build" ^
    --add-data "qml;qml" ^
    --add-data "assets;assets" ^
    --add-data "%QML_SRC%\QtQuick3D;%QML_DST%/QtQuick3D" ^
    --add-data "%QML_SRC%\QtQuick;%QML_DST%/QtQuick" ^
    --add-data "%QML_SRC%\QtQml;%QML_DST%/QtQml" ^
    --add-data "%QML_SRC%\QtMultimedia;%QML_DST%/QtMultimedia" ^
    --hidden-import PySide6.QtMultimedia ^
    --hidden-import PySide6.QtQuick ^
    --hidden-import PySide6.QtQuick3D ^
    --hidden-import PySide6.QtQuickControls2 ^
    --hidden-import PySide6.QtQml ^
    --hidden-import PySide6.QtWidgets ^
    --hidden-import PySide6.QtNetwork ^
    --hidden-import PySide6.QtOpenGL ^
    --hidden-import PySide6.QtShaderTools ^
    --hidden-import PIL ^
    --hidden-import numpy ^
    --hidden-import aquarium_3d ^
    --hidden-import maze_3d ^
    --hidden-import pipes_3d ^
    --hidden-import retro_3d ^
    --hidden-import easter_egg_assets ^
    --exclude-module PySide6.QtWebEngineCore ^
    --exclude-module PySide6.QtWebEngineWidgets ^
    --exclude-module PySide6.QtWebEngineQuick ^
    --exclude-module PySide6.QtPdf ^
    --exclude-module PySide6.QtPdfWidgets ^
    --exclude-module PySide6.Qt3DCore ^
    --exclude-module PySide6.QtCharts ^
    --exclude-module PySide6.QtGraphs ^
    --exclude-module PySide6.QtDesigner ^
    main.py

if errorlevel 1 (
    echo [ERROR] PyInstaller build failed.
    exit /b 1
)

echo [4/4] Finalizing output directory...
if "%MODE%"=="--onefile" (
    set "OUT_DIR=%ROOT_DIR%\dist"
    set "EXE_PATH=%ROOT_DIR%\dist\AquaLumbarLock.exe"
) else (
    set "OUT_DIR=%ROOT_DIR%\dist\AquaLumbarLock"
    set "EXE_PATH=%ROOT_DIR%\dist\AquaLumbarLock\AquaLumbarLock.exe"
)

copy /y "%ROOT_DIR%\README.md" "%OUT_DIR%\" >nul
copy /y "%ROOT_DIR%\requirements.txt" "%OUT_DIR%\" >nul

echo.
echo [DONE] Output ready:
echo   "%EXE_PATH%"
echo Optionally place a custom aquarium.mp4 next to the .exe at any time.

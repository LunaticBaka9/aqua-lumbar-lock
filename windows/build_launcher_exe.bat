@echo off
setlocal
cd /d "%~dp0\.."

where gcc >nul 2>nul
if %errorlevel% equ 0 (
    echo Compiling AquaLumbarLock.exe with MinGW gcc...
    gcc -O2 -Wall -mwindows -municode "%~dp0AquaLumbarLock.c" -o "%CD%\AquaLumbarLock.exe"
    if errorlevel 1 exit /b 1
    echo [DONE] Created "%CD%\AquaLumbarLock.exe"
    exit /b 0
)

where cl >nul 2>nul
if %errorlevel% equ 0 (
    echo Compiling AquaLumbarLock.exe with MSVC cl...
    cl /nologo /O2 /W3 "%~dp0AquaLumbarLock.c" user32.lib /link /SUBSYSTEM:WINDOWS /OUT:"%CD%\AquaLumbarLock.exe"
    if errorlevel 1 exit /b 1
    del /q "%CD%\AquaLumbarLock.obj" >nul 2>nul
    echo [DONE] Created "%CD%\AquaLumbarLock.exe"
    exit /b 0
)

echo [ERROR] Neither MinGW gcc nor MSVC cl was found in PATH.
echo You can use windows\build_exe.bat (PyInstaller) instead.
exit /b 1

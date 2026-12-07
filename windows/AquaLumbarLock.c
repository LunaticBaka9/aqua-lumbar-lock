/*
 * Lightweight Win32 GUI (.exe) entry-point launcher for Aqua Lumbar Lock.
 * Launches .venv\Scripts\pythonw.exe (or pythonw.exe in PATH) with main.py
 * without popping up a console window, forwarding all CLI arguments.
 */

#define UNICODE
#define _UNICODE
#define WIN32_LEAN_AND_MEAN

#include <stdio.h>
#include <windows.h>
#include <wchar.h>

static int file_exists(const wchar_t *path) {
    DWORD attrs = GetFileAttributesW(path);
    return (attrs != INVALID_FILE_ATTRIBUTES) && !(attrs & FILE_ATTRIBUTE_DIRECTORY);
}

static int find_in_path(const wchar_t *exe_name, wchar_t *out_buf, DWORD out_len) {
    DWORD n = SearchPathW(NULL, exe_name, NULL, out_len, out_buf, NULL);
    return n > 0 && n < out_len;
}

int WINAPI wWinMain(HINSTANCE hInst, HINSTANCE hPrev, LPWSTR lpCmdLine, int nShowCmd) {
    (void)hInst;
    (void)hPrev;
    (void)nShowCmd;

    wchar_t exe_path[MAX_PATH];
    DWORD len = GetModuleFileNameW(NULL, exe_path, MAX_PATH);
    if (len == 0 || len >= MAX_PATH) {
        MessageBoxW(NULL, L"Failed to resolve executable path.", L"Aqua Lumbar Lock", MB_ICONERROR);
        return 1;
    }

    wchar_t *last_sep = wcsrchr(exe_path, L'\\');
    if (!last_sep) {
        last_sep = wcsrchr(exe_path, L'/');
    }
    if (last_sep) {
        *last_sep = L'\0';
    }

    wchar_t main_py[MAX_PATH];
    swprintf(main_py, MAX_PATH, L"%ls\\main.py", exe_path);
    if (!file_exists(main_py)) {
        MessageBoxW(
            NULL,
            L"Cannot find main.py next to AquaLumbarLock.exe.",
            L"Aqua Lumbar Lock",
            MB_ICONERROR
        );
        return 1;
    }

    wchar_t python_bin[MAX_PATH];
    swprintf(python_bin, MAX_PATH, L"%ls\\.venv\\Scripts\\pythonw.exe", exe_path);
    if (!file_exists(python_bin)) {
        swprintf(python_bin, MAX_PATH, L"%ls\\.venv\\Scripts\\python.exe", exe_path);
    }
    if (!file_exists(python_bin)) {
        if (!find_in_path(L"pythonw.exe", python_bin, MAX_PATH) &&
            !find_in_path(L"python.exe", python_bin, MAX_PATH)) {
            MessageBoxW(
                NULL,
                L"Python (pythonw.exe / python.exe) was not found.\n"
                L"Please install Python 3.10+ and PySide6, or build the standalone .exe with windows\\build_exe.bat.",
                L"Aqua Lumbar Lock",
                MB_ICONERROR
            );
            return 1;
        }
    }

    size_t extra_len = lpCmdLine ? wcslen(lpCmdLine) : 0;
    size_t cmd_cap = MAX_PATH * 2 + extra_len + 32;
    wchar_t *cmd_line = (wchar_t *)HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, cmd_cap * sizeof(wchar_t));
    if (!cmd_line) {
        return 1;
    }

    if (extra_len > 0) {
        swprintf(cmd_line, cmd_cap, L"\"%ls\" \"%ls\" %ls", python_bin, main_py, lpCmdLine);
    } else {
        swprintf(cmd_line, cmd_cap, L"\"%ls\" \"%ls\"", python_bin, main_py);
    }

    STARTUPINFOW si;
    PROCESS_INFORMATION pi;
    ZeroMemory(&si, sizeof(si));
    ZeroMemory(&pi, sizeof(pi));
    si.cb = sizeof(si);

    BOOL ok = CreateProcessW(
        python_bin,
        cmd_line,
        NULL,
        NULL,
        FALSE,
        CREATE_NO_WINDOW,
        NULL,
        exe_path,
        &si,
        &pi
    );

    HeapFree(GetProcessHeap(), 0, cmd_line);

    if (!ok) {
        MessageBoxW(NULL, L"Failed to start Python runtime.", L"Aqua Lumbar Lock", MB_ICONERROR);
        return 1;
    }

    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    return 0;
}

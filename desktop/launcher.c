/* No terminal, shell expansion, installer or working-directory dependency. */
#ifdef _WIN32
#define UNICODE
#include <windows.h>
#include <wchar.h>
int WINAPI WinMain(HINSTANCE a,HINSTANCE b,LPSTR args,int show) {
    WCHAR folder[32768], command[32768], exe[32768];
    DWORD n=GetModuleFileNameW(NULL,folder,32768);
    if (!n || n>=32000) return 2;
    *wcsrchr(folder,L'\\')=0;
    swprintf(exe,32768,L"%ls\\runtime\\pythonw.exe",folder);
    swprintf(command,32768,L"\"%ls\" -E -s -B \"app\\desktop\\app.py\"",exe);
    STARTUPINFOW start={0};
    PROCESS_INFORMATION proc={0};
    start.cb=sizeof(start);
    if (!CreateProcessW(exe,command,NULL,NULL,FALSE,CREATE_NO_WINDOW,NULL,folder,&start,&proc)) {
        MessageBoxW(NULL,L"Extract the entire ZIP before starting Live Stream Control.",L"Live Stream Control",MB_ICONERROR);
        return 1;
    }
    CloseHandle(proc.hThread);
    CloseHandle(proc.hProcess);
    return 0;
}
#else
#include <mach-o/dyld.h>
#include <libgen.h>
#include <unistd.h>
#include <limits.h>
#include <stdlib.h>
int main(void) {
    char binary[PATH_MAX], resolved[PATH_MAX];
    uint32_t len=sizeof(binary);
    if (_NSGetExecutablePath(binary,&len) || !realpath(binary,resolved)) return 1;
    if (chdir(dirname(resolved)) || chdir("../Resources")) return 2;
    execl("runtime/bin/python3.12","runtime/bin/python3.12","-E","-s","-B","app/desktop/app.py",(char*)NULL);
    return 3;
}
#endif

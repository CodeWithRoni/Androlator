#pragma once
#include <windows.h>
#include <Xinput.h>
#include <WinHvPlatform.h>

namespace controls {
inline int androidButton(unsigned mask) {
    if(mask & XINPUT_GAMEPAD_DPAD_UP) return 19;
    if(mask & XINPUT_GAMEPAD_DPAD_DOWN) return 20;
    if(mask & XINPUT_GAMEPAD_DPAD_LEFT) return 21;
    if(mask & XINPUT_GAMEPAD_DPAD_RIGHT) return 22;
    if(mask & XINPUT_GAMEPAD_A) return 23;
    if(mask & XINPUT_GAMEPAD_B) return 4;
    if(mask & XINPUT_GAMEPAD_START) return 3;
    return 0;
}
inline int nextKey(){
    static WORD previous=0;
    XINPUT_STATE state{};
    if(XInputGetState(0,&state)!=ERROR_SUCCESS){previous=0;return 0;}
    auto pressed=state.Gamepad.wButtons & ~previous;
    previous=state.Gamepad.wButtons;
    return androidButton(pressed);
}
inline bool accelerated(){
    auto dll=LoadLibraryExW(L"WinHvPlatform.dll",nullptr,LOAD_LIBRARY_SEARCH_SYSTEM32);
    if(!dll) return false;
    auto fn=reinterpret_cast<decltype(&WHvGetCapability)>(GetProcAddress(dll,"WHvGetCapability"));
    WHV_CAPABILITY cap{};
    UINT32 bytes=0;
    bool present=fn && SUCCEEDED(fn(WHvCapabilityCodeHypervisorPresent,&cap,sizeof(cap),&bytes)) && cap.HypervisorPresent;
    FreeLibrary(dll);
    return present;
}
}

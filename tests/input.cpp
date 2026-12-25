#include "../apps/desktop/src/input/controls.hpp"
#include <cassert>
int main(){
    assert(controls::androidButton(0)==0);
    assert(controls::androidButton(XINPUT_GAMEPAD_A)==23);
    assert(controls::androidButton(XINPUT_GAMEPAD_B)==4);
    assert(controls::androidButton(XINPUT_GAMEPAD_DPAD_UP)==19);
    assert(controls::androidButton(XINPUT_GAMEPAD_DPAD_DOWN)==20);
    assert(controls::androidButton(XINPUT_GAMEPAD_DPAD_LEFT)==21);
    assert(controls::androidButton(XINPUT_GAMEPAD_DPAD_RIGHT)==22);
    return 0;
}

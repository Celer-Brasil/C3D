// Run the same APP1 entry point as the S31 with a base framebuffer and touch suffix.
#include <cassert>
#include <cstdio>
#include "../examples/orbit/main.cpp"

int main() {
    static uint16_t pixels[1024 * 600];
    CelerAppFrameTouches touch{};
    auto& frame = touch.assets.jobs.base;
    frame.abi = CELER_APP_V1;
    frame.bytes = sizeof(touch);
    frame.width = frame.stride = 1024;
    frame.height = 600;
    frame.pixels = pixels;
    touch.touchAbi = CELER_APP_TOUCH_V1;
    auto step = [&](unsigned dt, int x = -1, int y = -1) {
        frame.nowMs += dt;
        frame.deltaMs = dt;
        frame.touchX = x;
        frame.touchY = y;
        return orbit::core_app(&frame);
    };
    assert(orbit::core_app(nullptr) == 2);
    assert(step(0) == 0);
    assert(frame.right == 1024 && frame.bottom == 600);
    assert(pixels[0] != pixels[1024 * 599]);
    assert(touch.requestTouches == CELER_APP_TOUCH_V1);
    assert(step(20, 500, 300) == 0);
    assert(step(20, 600, 352) == 0);
    assert(orbit::yaw < 14 || orbit::yaw > 350);
    assert(orbit::pitch > 15);
    assert(step(20) == 0);
    touch.touchCount = 2;
    touch.touches[0] = {400, 300, 1, 0};
    touch.touches[1] = {500, 300, 2, 0};
    assert(step(20) == 0);
    touch.touches[1].x = 600;
    assert(step(20) == 0 && orbit::distance == 2.6f);
    touch.touchCount = 0;
    assert(step(20) == 0);
    assert(step(20, 512, 500) == 0);
    for (int i = 0; i < 19; ++i) assert(step(20, 512, 500) == 0);
    bool wave = false;
    for (auto hit : state(orbit::arena).hits) wave |= hit.height > 0 && hit.slot == 4;
    assert(wave && step(20) == 0);
    assert(step(20, 512, 350) == 0 && step(20) == 1);
    puts("Orbit APP1 OK");
}

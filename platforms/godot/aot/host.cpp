// Append to the generated translation unit for deterministic host replays.
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
static int64_t micros() {
    using namespace std::chrono;
    return duration_cast<microseconds>(steady_clock::now().time_since_epoch()).count();
}
static void logLine(const char *s) { fprintf(stderr, "%s\n", s); }
#ifdef C3D_SD_ASSETS
#include "host_asset.h"
#endif
#if defined(C3D_TEST) && defined(CELER_APP_TOUCH_V1)
static CelerAppFrameTouches touchApi;
static CelerAppFrameAssets &assetsApi = touchApi.assets;
static CelerAppFrameJobs &extended = assetsApi.jobs;
static CelerAppFrame &frame = extended.base;
#elif defined(C3D_SD_ASSETS)
static CelerAppFrameAssets assetsApi;
static CelerAppFrameJobs &extended = assetsApi.jobs;
static CelerAppFrame &frame = extended.base;
#elif defined(C3D_TEST) && defined(CELER_APP_JOBS_V1)
static CelerAppFrameJobs extended;
static CelerAppFrame &frame = extended.base;
#else
static CelerAppFrame frame;
#endif
static uint16_t pixels[600 * 1024];
static void stepHost(int ms, int x = -1, int y = -1) {
    frame.nowMs += ms;
    frame.deltaMs = ms;
    frame.touchX = x;
    frame.touchY = y;
#ifdef C3D_SD_ASSETS
    if (frame.bytes < sizeof(assetsApi)) frame.bytes = sizeof(assetsApi);
    assetsApi.assetAbi = CELER_APP_ASSETS_V1;
    assetsApi.loadAsset = readAsset;
#endif
    int rc = app::core_app(&frame);
#ifdef C3D_SD_ASSETS
    std::vector<uint8_t>().swap(assetBlock);
#endif
    if (rc > 1) {
        fprintf(stderr, "APP1 error %d at %u ms\n", rc, frame.nowMs);
        exit(1);
    }
}
#if defined(C3D_TEST) && defined(CELER_APP_TOUCH_V1)
static void stepTouches(int ms, std::initializer_list<CelerAppPoint> points) {
    if (points.size() > 5) abort();
    auto bytes = frame.bytes;
    frame.bytes = sizeof(touchApi);
    touchApi.touchAbi = CELER_APP_TOUCH_V1;
    touchApi.touchCount = 0;
    for (auto p : points) touchApi.touches[touchApi.touchCount++] = p;
    stepHost(ms, points.size() ? points.begin()->x : -1, points.size() ? points.begin()->y : -1);
    frame.bytes = bytes;
}
#endif
static void capture(const char *path) {
    auto f = fopen(path, "wb");
    if (!f)
        exit(1);
    if (fwrite(pixels, 1, sizeof pixels, f) != sizeof pixels)
        exit(1);
    fclose(f);
}
#ifndef C3D_TEST
int main(int argc, char **argv) {
#ifdef C3D_SD_ASSETS
    if (argc > 3) modulePath = argv[3];
#endif
    frame.abi = CELER_APP_V1;
    frame.bytes = sizeof(frame);
    frame.width = frame.stride = 1024;
    frame.height = 600;
    frame.pixels = pixels;
    frame.log = logLine;
    frame.micros = micros;
    stepHost(0);
    int duration = argc > 1 ? atoi(argv[1]) : 0;
    for (int i = 0; i < duration && !app::quit; i += 16)
        stepHost(app::lo(16, duration - i));
    if (argc > 2)
        capture(argv[2]);
}
#endif

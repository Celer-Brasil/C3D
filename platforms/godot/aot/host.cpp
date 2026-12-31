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
#if defined(C3D_SD_ASSETS) || WITH_AUDIO
#include "host_asset.h"
#endif
#if WITH_AUDIO
#include "celer_audio_bank.h"
static CelerAppFrameAudio soundApi;
static CelerAppFrameTouches &touchApi = soundApi.touch;
static std::vector<uint8_t> soundData;
static unsigned soundSamples, soundNonzero, queuedSamples;
static const uint8_t *readSounds(void *, uint32_t size, uint32_t expected) {
    if (size > celer_audio::limit) return nullptr;
    if (soundData.empty()) {
        soundData.resize(size);
        if (!celer_audio::read(modulePath, size, soundData.data(), [](const char *) { return true; })) {
            soundData.clear();
            return nullptr;
        }
        uint32_t crc = ~0u;
        for (uint8_t v : soundData) {
            crc ^= v;
            for (int i = 0; i < 8; ++i)
                crc = (crc >> 1) ^ ((crc & 1) ? 0xedb88320u : 0);
        }
        if (~crc != expected) { soundData.clear(); return nullptr; }
    }
    return soundData.data();
}
static int hostPcm(void *, const int16_t *samples, int count) {
    if (count < 0) { queuedSamples = 0; return 0; }
    for (int i=0; i<count; ++i) if (samples[i]) ++soundNonzero;
    soundSamples += count;
    queuedSamples += count;
    return queuedSamples * 1000 / 11025;
}
#elif defined(C3D_TEST) && defined(CELER_APP_TOUCH_V1)
static CelerAppFrameTouches touchApi;
#endif
#if WITH_AUDIO || (defined(C3D_TEST) && defined(CELER_APP_TOUCH_V1))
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
#if WITH_AUDIO
    frame.bytes = sizeof(soundApi);
    soundApi.audioAbi = CELER_APP_AUDIO_V1;
    soundApi.soundBank = readSounds;
    soundApi.pcm = hostPcm;
    unsigned consumed = ms * 11025 / 1000;
    queuedSamples -= consumed > queuedSamples ? queuedSamples : consumed;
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
#if defined(C3D_SD_ASSETS) || WITH_AUDIO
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

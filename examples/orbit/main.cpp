// Free-camera APP1 example. The compact model pack is linked into the app.
#include "celer_app.h"
#include "core.cpp"
#include "../../platforms/celeros/app_frame.h"
#include "orbit_models.inc"

namespace orbit {
alignas(State) static uint8_t arena[kArena + sizeof(models)];
static bool ready;
static float yaw, pitch, distance, span;
static int scale, slow, fast, x, y, startX, startY;
static unsigned count, first, second, since;
static bool tap, held;

static unsigned set(int key, int value, int slot = 0) {
    return core_set(arena, key | (slot << 8), value);
}

static bool start() {
    set(SetReset, 0);
    __builtin_memcpy(arena + kArena, models, sizeof(models));
    if (set(SetPack, kArena) != 7) return false;
    set(SetView, -1);
    set(SetSkyTop, 0x3261a7);
    set(SetSkyBottom, 0xb7e6f2);
    set(SetAmbient, 0x667495);
    set(SetFog, 0xb7e6f2);
    set(SetFogFar, 14000);
    set(SetDirectionX, -333333);
    set(SetDirectionY, 666667);
    set(SetDirectionZ, -666667);
    set(SetLightKind, DirectionalLight);
    set(SetLightColor, 0xffe0b0);
    set(SetLightPower, 1200);
    set(SetLightX, 3000, 1);
    set(SetLightY, 2000, 1);
    set(SetLightZ, 3000, 1);
    set(SetDirectionX, -1500000, 1);
    set(SetDirectionY, -2000000, 1);
    set(SetDirectionZ, -2000000, 1);
    set(SetConeInner, 984808, 1);
    set(SetConeOuter, 913545, 1);
    set(SetLightKind, SpotLight, 1);
    set(SetLightColor, 0xff9955, 1);
    set(SetLightPower, 14000, 1);
    set(SetMipmaps, 1);
    set(SetFocal, 575);
    const int xy[] = {384, 384 << 16, (-384 & 65535), -384 * 65536};
    for (int i = 0; i < 4; ++i) {
        int mesh = i % 2;
        if (!set(SetMesh, mesh, i) || !set(SetReflectionMesh, 3 + mesh, i) ||
            !set(SetLod, (5 + mesh) | (28 << 12) | (3 << 24), i)) return false;
        set(SetXY, xy[i], i);
        set(SetYaw, (i + 1) * 16384, i);
        set(SetShadow, 450, i);
        set(SetClip, 0, i);
        set(SetPlayback, mesh ? PingPong : Repeat, i);
    }
    yaw = 14; pitch = 6; distance = 5.1f; scale = 4;
    return set(SetMesh, 2, 4) && set(SetZ, 75, 4) && set(SetScale, 4000, 4) &&
        set(SetShader, Water, 4) && set(SetUniform, 55, 4) &&
        set(SetUniform+1, 1000, 4) && set(SetUniform+2, 1000, 4) && set(SetReflection, 650, 4);
}

static void ripple(int px, int py) {
    unsigned hit = core_get(arena, 16 | (px << 8) | (py << 18), 75);
    if (hit >= (1u << 30)) return;
    auto pack = [](int v) { return min(2047, (v - 16384 + 4) >> 3) & 4095; };
    set(SetRipple, pack(hit & 32767) | (pack(hit >> 15) << 12) | (110 << 24), 4);
}

static bool camera(CelerAppFrame& f) {
    auto* touch = reinterpret_cast<CelerAppFrameTouches*>(&f);
    int px = f.touchX, py = f.touchY;
    unsigned n = px >= 0 && py >= 0, a = 0, b = 0;
    float d = 0;
    if (f.bytes >= sizeof(*touch) && touch->touchAbi == CELER_APP_TOUCH_V1) {
        touch->requestTouches = CELER_APP_TOUCH_V1;
        if (touch->touchCount) {
            n = touch->touchCount > 1 ? 2 : 1;
            auto& p = touch->touches[0];
            px = p.x; py = p.y; a = p.id;
            if (n == 2) {
                auto& q = touch->touches[1];
                b = q.id;
                float dx = px - q.x, dy = py - q.y;
                d = root(dx * dx + dy * dy);
            }
        }
    }
    unsigned elapsed = f.nowMs - since;
    bool same = count == n && first == a && second == b;
    if (!n) {
        if (count && tap && elapsed <= 300) return true;
        if (!count) yaw += 0.028f * f.deltaMs;
    } else if (n == 2) {
        if (same && span >= 8 && d >= 8) distance = max(2.6f, min(9.f, distance * span / d));
        tap = false;
        span = d;
    } else if (!same) {
        startX = px; startY = py; since = f.nowMs;
        held = false; tap = !count;
    } else {
        int dx = px - startX, dy = py - startY;
        if (dx * dx + dy * dy > 64) tap = false;
        if (tap && !held && elapsed >= 350) { held = true; ripple(px, py); }
        if (!tap) {
            yaw -= (px - x) * (180.f / 1024);
            pitch = max(6.f, min(85.f, pitch + (py - y) * .2f));
        }
    }
    first = a; second = b; count = n; x = px; y = py;
    yaw -= 360 * floorInt(yaw / 360);
    int horizontal = int(yaw * (65536.f / 360)), vertical = int(pitch * (65536.f / 360));
    float radius = distance * cosine(vertical) * 1000;
    set(SetEyeX, floorInt(radius * cosine(horizontal) + .5f));
    set(SetEyeY, floorInt(radius * sine(horizontal) + .5f));
    set(SetEyeZ, floorInt(940.5f + distance * sine(vertical) * 1000));
    set(SetAtZ, 940);
    return false;
}

static void adapt(int us) {
    slow = us > 18000 && scale < 8 ? slow + 1 : max(0, slow - 2);
    fast = us < 15500 && scale > 4 ? fast + 1 : max(0, fast - 2);
    if (slow >= 4 || fast >= 20) {
        scale += slow >= 4 ? 2 : -2;
        slow = fast = 0;
    }
}

extern "C" uint32_t core_app(CelerAppFrame* f) {
    if (!f || f->abi != CELER_APP_V1 || f->bytes < sizeof(*f) ||
        f->width != 1024 || f->height != 600) return 2;
    if (!ready && !(ready = start())) return 3;
    if (camera(*f)) return 1;
    return drawAppFrame(*f, arena, scale, f->deltaMs, adapt) ? 0 : 4;
}
} // namespace orbit

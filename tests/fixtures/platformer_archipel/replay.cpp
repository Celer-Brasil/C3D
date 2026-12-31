#include <cassert>
#if WITH_TOUCH_BUTTONS && defined(CELER_APP_JOBS_V1)
#include <thread>
#endif
using namespace app;
static_assert((WORLD_ONLY || (WITH_TOUCH_BUTTONS && INPUT_HOOK)) && WITH_LABEL3 && WITH_UNIQUE_NAMES && WITH_MOVING_COPIES);
extern "C" int rasterProbes(bool, uint16_t*);
extern "C" int rasterCopyPose(int, float *);

static void checkPhysicsSlots() {
    SlotSet<97> slots{};
    slots.set(31, true);
    slots.set(32, true);
    slots.set(96, true);
    assert(slots.next(1, 96) == 31);
    slots.set(32, false);
    slots.set(60, true);
    assert(slots.next(32, 96) == 60);
    slots.set(61, true);
    assert(slots.next(61, 96) == 61);
    assert(slots.next(62, 95) > 95 && slots.next(62, 96) == 96);
    assert(slots.next(97, 96) > 96);
    int lastSlot = -1, probes = 0, rigid = 0;
    castSlots.each([&](int id) {
        assert(lastSlot < id && id <= high && nodes[id].inside);
        lastSlot = id;
        ++probes;
    });
    assert(probes == 8);
    for (int i = 1; i <= MAX_NODES; ++i)
        assert(castSlots.has(i) == bool(nodes[i].def && def(i).kind == K_RayCast3D));
    for (int i = 0; i < BODY_COUNT; ++i) {
        assert(rigidSlots.has(i) == (bodies[i].kind == 1));
        if (rigidSlots.has(i) && states[i].id) ++rigid;
    }
    assert(rigid == 4);
    // Destroy a detached probe, then reuse its slot for a different class.
    int temp = create(nodes[lastSlot].def, 0, 0);
    assert(temp > 63 && castSlots.has(temp) && !nodes[temp].inside);
    destroy(temp);
    assert(!castSlots.has(temp));
    int other = create(nodes[root].def, 0, 0);
    assert(other == temp && !castSlots.has(other));
    destroy(other);
    flush();
}

#if WITH_TOUCH_BUTTONS
// Compare the packed path with the unoptimized, per-channel equation over
// real 4-bit sprites. Include the transparent corners and clipped edges.
static void checkFilter(int id) {
    auto item = last[id];
    assert(item.active && item.image >= 0 && linearRects[item.def]);
    const auto &im = images[item.image];
    int ax = roundToInt(im.x * AZ), ay = roundToInt(im.y * AZ);
    int w = 177, h = 153;
    item.box = {0, 0, w, h};
    item.texture = 8;
    TextureAxis u{0, w, roundToInt(im.w * AZ), 0, true, float(w)};
    TextureAxis v{0, h, roundToInt(im.h * AZ), 0, false, float(h)};
    auto saved = dirty;
    dirty = {2, 1, w - 1, h - 2};
    static uint16_t output[1024 * 153];
    auto *prev = screen;
#ifdef CELER_APP_JOBS_V1
    CelerAppFrameJobs jobs{};
    jobs.base = *prev;
    jobs.base.bytes = sizeof(jobs);
    screen = &jobs.base;
    struct Worker {
        std::thread thread;
        int calls = 0, joins = 0;
    } worker;
    jobs.ctx = &worker;
    jobs.forkFrame = [](void *ctx, void (*fn)(void *), void *arg) {
        auto &w = *static_cast<Worker *>(ctx);
        if (++w.calls == 1) return 0; // busy, redraw both halves locally
        w.thread = std::thread(fn, arg);
        return 1;
    };
    jobs.joinFrame = [](void *ctx) {
        auto &w = *static_cast<Worker *>(ctx);
        w.thread.join();
        ++w.joins;
    };
#else
    auto local = *prev;
    screen = &local;
#endif
    screen->pixels = output;
    for (auto tint : {0xffffffffu, 0x9382f3c5u}) {
        TintScope scope(tint);
        item.tint = tint;
        for (int i = 0; i < h * 1024; ++i) output[i] = pixel(i);
        textureRect(item, id);
        for (int y = 0; y < h; ++y) for (int x = 0; x < w; ++x) {
            int i = y * 1024 + x;
            if (x < dirty.x || y < dirty.y || x >= dirty.r || y >= dirty.b) {
                assert(output[i] == pixel(i));
                continue;
            }
            auto a = linearPair(u, x, ax), b = linearPair(v, y, ay);
            auto mix = [](int p, int q, int t) { return (p * (32-t) + q*t + 16) / 32; };
            for (int shift : {0, 5, 11}) {
                int mask = shift == 5 ? 63 : 31;
                auto tap = [&](int sx, int sy) {
                    int k = sy * AW + sx;
                    int code = (atlas[k/2] >> (4*(k%2))) & 15;
                    int ink = tintPaint(palette[item.image*16 + code]);
                    int alpha = code ? (atlasOpacity(item.image, sx, sy)*(tint>>24)+127)/255 : 0;
                    return mix((i >> shift) & mask, (ink >> shift) & mask, alpha);
                };
                auto line = [&](int sy) { return mix(tap(a.first, sy), tap(a.second, sy), a.weight); };
                assert(((pixel(output[i]) >> shift) & mask) == mix(line(b.first), line(b.second), b.weight));
            }
        }
    }
#ifdef CELER_APP_JOBS_V1
    assert(worker.calls == 2 && worker.joins == 1);
#endif
    screen = prev;
    dirty = saved;
}
#endif

// Compare the two-pass billboard filter to independent four-tap samples
// across fractional origins, odd glyph widths, clipping and translucent ink.
static void checkBillboard(Glyph glyph) {
    static uint16_t buffer[1024 * 180];
    auto *saved = screen;
    CelerAppFrame tmp = *screen;
    tmp.pixels = buffer;
    screen = &tmp;
    int oldTop = textTop, oldBottom = textBottom;
    assert(glyph.w > 2 && glyph.h > 2 && glyph.w < 64 && glyph.h < 80);
    glyph.w -= !(glyph.w & 1);
    for (float scale : {.625f, 1.f, 1.4375f}) {
        for (float origin : {-4.25f, 22.5f, 1016.875f}) {
            TextPlane plane{origin, -1.125f, scale, 0, 0, scale, 1.f/(scale*scale), true};
            for (int i=0; i<1024*180; ++i) buffer[i] = pixel(i);
            const int ink = 0x173a9d;
            plane.glyph(glyph, 0, 0, ink);
            const int left = hi(0, int(origin-scale*.5f));
            for (int y=0; y<180; ++y) {
                float v = ((y+.5f-plane.y)*scale)*plane.inverse;
                float u = ((left+.5f-origin)*scale)*plane.inverse;
                for (int x=0; x<1024; ++x) {
                    int k = y*1024+x;
                    uint16_t expected = pixel(k);
                    if (x >= left) {
                        int a = plane.sample(glyph,u,v);
                        blend(expected, ink, (a*(ink>>16)+7)/15);
                        u += scale*plane.inverse;
                    }
                    assert(buffer[k] == expected);
                }
            }
        }
    }
    screen = saved;
    textTop = oldTop;
    textBottom = oldBottom;
}

static void comparePoses(int coins) {
    int first = nodes[coins].first;
    int a = find(first, "Animation"), b = find(nodes[first].next, "Animation");
    for (int sample = 0; sample < 5; ++sample) {
        nodes[a].at = .125f + .5f * sample;
        nodes[b].at = .625f;
        stepHost(0);
        for (int i = 0; i < 2; ++i) {
            float v[12]{};
            constexpr int stageCopies = WITH_BILLBOARDS ? 2 : 0;
            assert(rasterCopyPose(i+stageCopies, v) == 73+stageCopies);
            // Invert the axis change (-Z, -X, Y) for both basis and origin.
            printf("POSE [%d,%d,%.7g,%.7g,%.7g,%.7g,%.7g,%.7g,%.7g,%.7g,%.7g,%.7g,%.7g,%.7g]\n",
                   sample, i, -v[1], v[2], -v[0], v[7], -v[8], v[6],
                   -v[10], v[11], -v[9], v[4], -v[5], v[3]);
        }
    }
    nodes[a].at = nodes[b].at = 0;
}

// Freeze physics and the camera. Seeking the other coins must invalidate the
// affected pixels, and seeking back must reproduce the entire first frame.
static void checkSpin(int coins) {
    static uint16_t before[600 * 1024];
    float saved[MAX_NODES + 1]{};
    for (int sample = 0; sample < 4; ++sample) {
        for (int id = nodes[coins].first; id; id = nodes[id].next) {
            int k = find(id, "Animation");
            auto &clip = nodes[k];
            if (!same(str(clip.animation), "spin")) continue;
            if (!sample) saved[k] = clip.at;
            clip.at = sample == 3 ? saved[k] : sample == 1 ? .625f : .125f;
        }
        stepHost(0);
        if (!sample) {
            memcpy(before, pixels, sizeof(pixels));
            capture("spin-a.raw");
#if WITH_BILLBOARDS
            uint16_t faces[6]{};
            assert(rasterProbes(false,faces)==7);
            stepHost(0);
            int different=0;
            for (unsigned i=0; i<sizeof(pixels)/sizeof(*pixels); ++i)
                different += pixels[i]!=before[i];
            printf("PROBES %d",different);
            for (auto c : faces) printf(" %04x",c);
            printf("\n");
            fflush(stdout);
            assert(different>0);
            rasterProbes(true,faces);
            stepHost(0);
            assert(!memcmp(before,pixels,sizeof(pixels)));
#endif
        } else if (sample == 1) {
            int changed = 0;
            for (unsigned i = 0; i < sizeof(pixels)/sizeof(*pixels); ++i)
                changed += pixels[i] != before[i];
            assert(changed > 0);
            printf("SPIN %d\n", changed);
            capture("spin-b.raw");
        } else if (sample == 2) {
            assert(!memcmp(before, pixels, sizeof(pixels)));
        }
    }
}

static void checkBurst(int coin) {
    int id = find(coin, "CPUParticles3D");
    unsigned e = 0;
    while (e < sizeof(emitters)/sizeof(*emitters) && emitters[e][0] != nodes[id].def) ++e;
    assert(id && e < sizeof(emitters)/sizeof(*emitters));
    auto &b = burstState[e];
    const auto &s = bursts[emitters[e][1]];
    assert(b.gen == nodes[id].gen && b.age > 0 && s.count == 16);
    assert(s.additive && !s.volume && s.radius == .4f && s.randomness == .2f);
    assert((s.color[0] >> 16) == 32 && (s.color[16] >> 16) == 0);
    auto p = nodes[coin].v[P_position];
    assert(__builtin_fabsf(b.x-p.x-s.origin[0]) < .0001f);
    assert(__builtin_fabsf(b.y-p.y-s.origin[1]) < .0001f);
    assert(__builtin_fabsf(b.z-p.z-s.origin[2]) < .0001f);
    // Keep every other object fixed and sample only the lifetime curve.
    static uint16_t clean[600 * 1024];
    float saved = b.age;
    unsigned rng = seed;
    b.age = 0;
    stepHost(0);
    memcpy(clean, pixels, sizeof(pixels));
    capture("burst-start.raw");
    b.age = .1f;
    stepHost(0);
    int changed = 0;
    for (unsigned i = 0; i < sizeof(pixels)/sizeof(*pixels); ++i)
        changed += pixels[i] != clean[i];
    assert(changed && seed == rng);
    printf("SPARKS %d\n", changed);
    capture("burst-peak.raw");
    b.age = .9999f;
    stepHost(0);
    assert(!memcmp(clean, pixels, sizeof(pixels)));
    b.age = saved;
    stepHost(0);
}

#if TRAIL_COUNT
extern "C" void rasterLampPose(int, float *);
static void checkShots() {
    static_assert(TRAIL_COUNT == 3 && TRAIL_POINTS == 48);
    int total = 0;
    for (int e = 0; e < TRAIL_COUNT; ++e) {
        auto &state = trailState[e];
        auto &spec = trails[e];
        int body = states[spec.body].id;
        assert(body && state.id && state.gen == nodes[state.id].gen && nodes[state.id].parent == body);
        assert(state.live > 0 && state.live <= 16);
        total += state.live;
        float prev = -1;
        for (int j = 1; j <= state.live; ++j) {
            auto &p = trailPoints[spec.first + (state.next - j + 16) % 16];
            assert(p.age >= 0 && p.age < .4f && p.age > prev);
            prev = p.age;
        }
        float pose[5];
        rasterLampPose(1 + e, pose);
        auto pos = nodes[body].v[P_position];
        assert(__builtin_fabsf(pos.x - pose[0]) < .0001f && __builtin_fabsf(pos.y - pose[1]) < .0001f &&
               __builtin_fabsf(pos.z - pose[2]) < .0001f);
        int lamp = find(body, "OmniLight3D");
        assert(lamp && pose[4] > 0 && __builtin_fabsf(nodes[lamp].v[P_omni_range].real() - pose[3]) < .0001f);
    }
    static uint16_t saved[600*1024];
    auto changed = [&]() {
        int count = 0;
        for (int i = 0; i < 600*1024; ++i) count += saved[i] != pixels[i];
        return count;
    };
    stepHost(0);
    memcpy(saved, pixels, sizeof(saved));
    for (auto &s : trailState) nodes[s.id].v[P_visible] = boolean(false);
    stepHost(0);
    int trail = changed();
    capture("fire-no-trail.raw");
    memcpy(saved, pixels, sizeof(saved));
    for (auto &t : trails) nodes[find(states[t.body].id, "OmniLight3D")].v[P_visible] = boolean(false);
    stepHost(0);
    int light = changed();
    printf("TRAIL %d %d %d\n", total, trail, light);
    assert(trail && light);
    for (auto &s : trailState) nodes[s.id].v[P_visible] = boolean(true);
    for (auto &t : trails) nodes[find(states[t.body].id, "OmniLight3D")].v[P_visible] = boolean(true);
    int body = states[trails[0].body].id;
    int player = find(body, "AnimationPlayer"), sphere = find(body, "Sphere"), lamp = find(body, "OmniLight3D");
    float previous = -1;
    for (float time : {0.f, .25f, .75f, 1.f, 1.25f, 1.5f, 1.75f}) {
        animate(player, "life", time, previous);
        printf("SHOT [%f,%f,%f,%s]\n", time, nodes[sphere].v[P_mesh_scale].real(),
               nodes[lamp].v[P_omni_range].real(), truth(nodes[sphere].v[P_visible]) ? "true" : "false");
        assert(truth(nodes[trailState[0].id].v[P_emitting]) == (time < 1.5f));
        previous = time;
    }
    // Existing particles continue fading without producing new positions.
    auto last = trailState[0].next;
    for (int k = 0; k < 50; ++k) advanceTrails();
    assert(trailState[0].next == last && !trailState[0].live);
    animate(player, "life", nodes[player].at, -1);
}
#endif

int main() {
    frame.abi = CELER_APP_V1;
    frame.bytes = sizeof(frame);
    frame.width = frame.stride = 1024;
    frame.height = 600;
    frame.pixels = pixels;
    frame.log = logLine;
    frame.micros = micros;
#ifdef C3D_SD_ASSETS
    // A firmware with either older ABI must stop before touching the tree.
    assert(core_app(&frame) == 101);
    frame.bytes = sizeof(CelerAppFrameJobs);
    assert(core_app(&frame) == 101);
    frame.bytes = sizeof(assetsApi);
    assert(core_app(&frame) == 101);
    assetsApi.assetAbi = CELER_APP_ASSETS_V1;
    assert(core_app(&frame) == 101 && assetReads == 0);
#endif
    stepHost(0);
#ifdef C3D_SD_ASSETS
    const auto bootReads = assetReads;
    assert(bootReads >= 4);
#endif
    int player = find(root, "Player"), coins = find(root, "Coins");
    int label = find(player, "%CoinCount");
    assert(player && label && coins && bodyFor[player] > 63);
    comparePoses(coins);
    for (int i = 0; i < 12; ++i) stepHost(65);
#if WITH_BILLBOARDS
    static_assert(sizeof(billboards)/sizeof(*billboards) == 1);
    static_assert(sizeof(billboardTex)/sizeof(*billboardTex) == 1);
    assert(find(root, "Stage/Reflection7") && find(root, "Stage/Label3D"));
    int billCount = 0;
    for (int i=1; i<=high; ++i) {
        if (!billboardIndex[nodes[i].def]) continue;
        V pose = transformAt(i,true), center = nodes[nodes[i].parent].v[P_position];
        assert(__builtin_fabsf(pose.x-center.x) < .001f && __builtin_fabsf(pose.y-center.y-.5f) < .001f);
        ++billCount;
    }
    assert(billCount == 73);
    assert(labels3[0].overlay.depth && labels3[0].overlay.end == 8.5f);
    // A real opaque surface must hide a glyph behind it, yet leave the
    // foreground and the player's no_depth_test counter untouched.
    float surface = overlaySurface(512,300);
    assert(surface > .4f && surface < 100);
    TextPlane plane{};
    plane.depth = surface + .25f;
    assert(!plane.visibleAt(512,300));
    plane.depth = surface - .25f;
    assert(plane.visibleAt(512,300));
    plane.depth = 0;
    assert(plane.visibleAt(512,300));
#else
    assert(textTop < textBottom);
    WorldText style = labels3[0];
    assert(style.billboard && style.fixed);
    V anchor = transformAt(label, true);
    TextPlane front, turned;
    assert(projectText(style, anchor, front));
    assert(front.linear);
    const char *digit = "0";
    auto &glyph = nextGlyph(digit, faces[widgets[widgetIndex[nodes[label].def]].face], false);
    checkBillboard(glyph);
    TextPlane nearest = front;
    nearest.linear = false;
    int transitions = 0;
    for (int y = 0; y < glyph.h; ++y)
        for (int x = 0; x < glyph.w; ++x) {
            int a = nearest.sample(glyph, x+.5f, y+.5f);
            int b = nearest.sample(glyph, x+1.5f, y+.5f);
            assert(front.sample(glyph, x+.5f, y+.5f) == a);
            assert(front.sample(glyph, x+1.f, y+.5f) == (a+b+1)/2);
            if (a != b) ++transitions;
        }
    assert(transitions && !front.sample(glyph,-.5f,0) && !nearest.sample(glyph,-.1f,0));
    assert(front.ax > 0 && front.ax == front.by && !front.ay && !front.bx);
    anchor.ry += 3.14159265f;
    anchor.x += 1;
    assert(projectText(style, anchor, turned));
    assert(front.ax == turned.ax && front.by == turned.by);
    style.fixed = false;
    assert(projectText(style, anchor, turned));
    assert(projectText(style, transformAt(label,true), front));
    assert(__builtin_fabsf(front.ax-turned.ax) > 0.001f);
#endif
    capture("initial.raw");
    // The script is signal-only. The original looping track runs on idle frames.
    int coin = nodes[coins].last, animation = find(coin, "Animation");
    assert(coin && animation && !tickSlots[0].has(coin) && !tickSlots[1].has(coin));
    assert(tickSlots[0].has(animation) && !tickSlots[1].has(animation));
    assert(same(str(nodes[animation].animation), "spin"));
    assert(tickSlots[1].has(player));
    assert(nodes[player].v[FIELD_coins].num() == 0);
    int count = 0;
    bool seenBurst[MAX_NODES+1]{};
    // Drive the player, never call the game's signal handler or write the counter.
    for (int id = nodes[coins].first; id; id = nodes[id].next) {
        auto &v = nodes[player].v;
        v[P_velocity] = vec3();
        v[P_position] = nodes[id].v[P_position];
        for (int k = 0; k < 3; ++k) stepHost(34);
        ++count;
        for (int ch = nodes[coins].first; ch; ch = nodes[ch].next) {
            int emitter = find(ch, "CPUParticles3D");
            assert(emitter);
            if (!seenBurst[emitter] && truth(nodes[emitter].v[P_emitting])) {
                seenBurst[emitter] = true;
                printf("BURST %s %s\n", str(nodes[id].v[P_name]), str(nodes[ch].v[P_name]));
            }
        }
        // The player capsule can collect both levels of a stack in one step.
        printf("COIN %s %d %s ", str(nodes[id].v[P_name]), v[FIELD_coins].num(),
               str(nodes[label].v[P_text]));
        int hidden = 0;
        for (int ch = nodes[coins].first; ch; ch = nodes[ch].next)
            if (!truth(nodes[find(ch, "Circle")].v[P_visible]))
                printf("%s%s", hidden++ ? "," : "", str(nodes[ch].v[P_name]));
        puts("");
        assert(hidden == v[FIELD_coins].num());
        assert(!truth(nodes[find(id, "Circle")].v[P_visible]));
        if (count == 1) {
#if WITH_BILLBOARDS
            static uint16_t glowPixels[(1024/BILLBOARD_SCALE)*(600/BILLBOARD_SCALE)];
            drawBillboards(glowPixels);
            int lit = 0;
            for (auto c : glowPixels) lit += c != 0;
            printf("GLOW %d\n", lit);
            assert(lit);
            int glow = find(id, "GlowSprite");
            float fade = nodes[glow].v[P_transparency].real();
            assert(fade > 0 && fade < 1 && truth(nodes[glow].v[P_visible]));
#endif
            capture("first.raw");
            checkBurst(id);
            checkSpin(coins);
        }
    }
    assert(count == 73 && same(str(nodes[label].v[P_text]), "73"));
#if WITH_BILLBOARDS
    assert(!truth(nodes[find(nodes[coins].first,"GlowSprite")].v[P_visible]));
#endif
    capture("last.raw");
#ifdef C3D_SD_ASSETS
    assert(assetReads == bootReads);
    printf("ASSETS reads=%u during_play=0\n", bootReads);
#endif
    for (int i = 0; i < 24; ++i) stepHost(50);
    for (int ch = nodes[coins].first; ch; ch = nodes[ch].next) {
        int emitter = find(ch, "CPUParticles3D");
        assert(seenBurst[emitter] && !truth(nodes[emitter].v[P_emitting]));
    }
    // Reopen the same scene after all 73 callbacks have created their state.
    // A stale property or signal connection must not survive the next load.
    int watermark = fieldHigh;
    for (int i = 0; i < 4; ++i) {
        change(sceneId("res://game.tscn"));
        assert(!error);
        stepHost(33);
        int actor = find(root, "Player"), first = find(root, "Coins/Coin1");
        assert(actor && first && nodes[actor].v[FIELD_coins].num() == 0);
        assert(truth(nodes[find(first, "Circle")].v[P_visible]));
        nodes[actor].v[P_position] = nodes[first].v[P_position];
        for (int j = 0; j < 3; ++j) stepHost(34);
        assert(nodes[actor].v[FIELD_coins].num() == 1);
        assert(fieldHigh == watermark);
    }
    // Move a previously dormant Area3D across the player. Both endpoints
    // live beyond bit 63. Losing the last manifold must clear the overlap.
    change(sceneId("res://game.tscn"));
    stepHost(65);
    player = find(root, "Player");
    coin = nodes[find(root, "Coins")].last;
    int shape = find(coin, "CollisionShape3D"), area = bodyFor[coin], actor = bodyFor[player];
    assert(shape && area > 63 && actor > 63 && bodySync[area] == Idle);
    auto overlap = [&]() { return states[area].overlap[actor / 32] & (1u << (actor % 32)); };
    assert(!overlap());
    V origin = nodes[coin].v[P_position];
    write(node(coin), P_position, nodes[player].v[P_position]);
    stepHost(34);
    assert(overlap() && nodes[player].v[FIELD_coins].num() == 1);
    write(node(shape), P_disabled, boolean(true));
    stepHost(34);
    assert(!overlap() && states[area].disabled == 1);
    write(node(shape), P_disabled, boolean(false));
    stepHost(34);
    assert(overlap() && nodes[player].v[FIELD_coins].num() == 1);
    write(node(coin), P_position, origin);
    stepHost(34);
    assert(!overlap() && bodySync[area] == Idle);
    // The packed GC scan must trace live lists, then ignore their old
    // property slots even when those slots still contain free-list links.
    collect();
    int temp = create(nodes[coin].def, 0, 0);
    assert(temp);
    V listRoot = array();
    append(listRoot, text("temporary field"));
    nodes[temp].v[P_name] = listRoot;
    collect();
    assert(lists[listRoot.i].marked && same(str(at(listRoot, 0)), "temporary field"));
    destroy(temp);
    flush();
    collect();
    assert(!error && !lists[listRoot.i].marked);
#if WITH_TOUCH_BUTTONS
    change(sceneId("res://game.tscn"));
    // Keep the scripted touch durations identical when the original project
    // caps physics at eight 120 Hz ticks per frame.
    auto advanceTouch = [](int ms, int x=-1, int y=-1) {
        if (ms*TICKS > 1000*MAX_STEPS) {
            stepHost(ms/2,x,y);
            ms -= ms/2;
        }
        stepHost(ms,x,y);
    };
    for (int k=0; k<14; ++k) advanceTouch(84);
    player = find(root,"Player");
    assert(touchCount == 2 && find(root,"TouchScreenUI/Virtual Joystick/Base/Tip"));
    checkFilter(find(root,"TouchScreenUI/Virtual Joystick/Base"));
    checkFilter(find(root,"TouchScreenUI/Virtual Joystick/Base/Tip"));
    capture("hud.raw");
    auto start = nodes[player].v[P_position];
    stepHost(34,133,414);
    assert(strength("move_forward") > .37f && strength("move_forward") < .38f);
    for (int k=0; k<5; ++k) advanceTouch(84,133,333);
    assert(strength("move_forward") > .99f && nodes[player].v[P_position].x > start.x + .5f);
    capture("walk.raw");
    stepHost(0);
    advanceTouch(84,850,285);
    assert(strength("jump") && !strength("move_forward") && nodes[player].v[P_position].y > start.y);
    capture("leap.raw");
    stepHost(34);
    for (int k=0; k<4; ++k) {
        advanceTouch(84,965,285);
        assert(strength("shoot"));
        advanceTouch(84);
    }
    assert(high > 540 && !error);
    capture("fire.raw");
#if TRAIL_COUNT
    checkShots();
#endif
    // The camera follows independently. Check the player's spawn directly,
    // allowing for the single gravity step after the script teleports it.
    auto spawn = nodes[player].v[FIELD_initial_position];
    assert(__builtin_fabsf(nodes[player].v[P_position].x - spawn.x) > .5f);
    advanceTouch(84,960,64);
    auto back = nodes[player].v[P_position];
    assert(strength("reset_position") && !strength("shoot"));
    assert(__builtin_fabsf(back.x - spawn.x) < .001f && __builtin_fabsf(back.z - spawn.z) < .001f);
    assert(__builtin_fabsf(back.y - spawn.y) < .002f);
    stepHost(34);
    assert(!strength("reset_position"));
    // A new level must not inherit a held action or leak any HUD nodes.
    stepHost(34,133,359);
    change(sceneId("res://game.tscn"));
    stepHost(34);
    assert(!error && !strength("move_forward") && touchCount == 2);
    // A tap shorter than a tick is still visible to physics exactly once.
    // Exercise the authored TouchScreenButton and the composite pad.
    for (int x : {850, 952}) {
        stepHost(0, x, x == 850 ? 285 : 504);
        assert(strength("jump"));
        stepHost(0);
        assert(!strength("jump"));
        accumulator = 0;
        stepHost(9);
        assert(actionState[actionSlot("jump")].physics == 3);
        stepHost(9);
        assert(!actionState[actionSlot("jump")].physics);
    }
#if TRAIL_COUNT
    for (auto &s : trailState) assert(!s.live);
#endif
#ifdef CELER_APP_TOUCH_V1
    // The game uses the original joystick script's event.index. Press fire
    // first, then move, then release fire without changing the joystick id.
    stepTouches(0, {});
    assert(touchApi.requestTouches == CELER_APP_TOUCH_V1);
    stepTouches(34, {{965,285,9,0}, {133,359,4,0}});
    assert(strength("shoot") && strength("move_forward") > .8f);
    assert(fingers[0].track == 9 && fingers[1].track == 4 && fingers[1].handled);
    stepTouches(34, {{133,414,4,0}, {965,285,9,0}, {850,285,13,0}});
    assert(strength("shoot") && strength("jump") && strength("move_forward") > .37f);
    assert(strength("move_forward") < .38f && fingers[1].track == 4);
    stepTouches(34, {{133,333,4,0}, {850,285,13,0}});
    assert(!strength("shoot") && strength("jump") && strength("move_forward") > .99f);
    stepTouches(34, {{133,333,4,0}, {952,504,2,0}});
    assert(strength("jump") && strength("move_forward") && fingers[0].track == 2);
    stepTouches(34, {{133,333,4,0}});
    assert(!strength("jump") && strength("move_forward") > .99f);
    stepTouches(34, {});
    assert(!strength("move_forward") && !strength("shoot") && !error);
    change(sceneId("res://game.tscn"));
    stepHost(34);
    puts("MULTI OK");
#endif
    puts("HUD OK");
#endif
    checkPhysicsSlots();
    printf("ARCHIPEL %d %d %d %d\n", count, high, BODY_COUNT, fieldHigh);
}

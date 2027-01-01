// Instrument the native renderer on the host without the S31 framebuffer.
#include <algorithm>
#include <chrono>
#define C3D_PROFILE_NS() std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now().time_since_epoch()).count()
#define C3D_PREVIEW
#include "core.cpp"

int main(int argc, char** argv) {
    Host host(1024, 600);
    if (argc != 4 || !host.file(argv[1], kFileAt)) return 1;
    void* mem = host.memory.data();
    CelerScreen screen{host.buffer[0].data(), host.w, host.w, host.h, 2, 2, nullptr, nullptr};
    const char* bench = std::getenv("C3D_BENCH");
    const bool measure = bench != nullptr;
    if (const char* scale = std::getenv("C3D_BENCH_SCALE"); measure && scale) {
        if (std::strcmp(scale,"2") && std::strcmp(scale,"4") && std::strcmp(scale,"6")) {
            std::fprintf(stderr,"C3D_BENCH_SCALE: use 2, 4 ou 6\n");
            return 1;
        }
        screen.arg = scale[0]-'0';
    }
    const char* mode = std::getenv("C3D_VERIFY_RETAINED");
    const bool verify = measure && mode;
    const bool retained = verify || (measure && !std::strcmp(bench,"retained"));
    const bool every = verify && !std::strcmp(mode, "all");
    std::vector<uint16_t> pixels(verify ? host.w*host.h : 0);
    std::vector<unsigned char> saved(verify ? kArena : 0);
    unsigned frames = 0, peak = 0, submitted = 0, lost = 0;
#if defined(C3D_SWAY) || defined(C3D_OCEAN)
    unsigned breeze = 0, least = ~0u, most = 0, surf = 0, low = ~0u, high = 0;
#endif
#ifdef C3D_ATMOSPHERE
    unsigned shadowFrames = 0, mirrorFrames = 0, warnings = 0, strikes = 0;
    unsigned lit = 0, dark = 0, dawn = 0, rain = 0, bolts = 0;
#endif
    using Clock = std::chrono::steady_clock;
    Clock::duration elapsed{};
    std::vector<double> times;
    uint64_t stages[3]{};
    const auto advance = [&](int dt, int axes) {
        const auto start = measure ? Clock::now() : Clock::time_point{};
        const uint32_t result = core_step(mem, dt, axes);
        if (dt == -1) return result != 0;
        dt &= 65535;
        if (result >> 8) std::printf("C3D_AUDIO %u %u\n", (result >> 1) & 127, result >> 8);
        if (measure) {
            if (retained) {
                screen.px = host.buffer[frames & 1].data();
                screen.flags = CELER_SCREEN_SWAP | CELER_SCREEN_RETAINED;
            }
            if (!result || !core_frame(mem, dt, &screen)) return false;
            // Excluir a copia de referencia e a comparacao pixel a pixel.
            if (frames) {
                const auto duration = Clock::now() - start;
                elapsed += duration;
                times.push_back(std::chrono::duration<double,std::milli>(duration).count());
                for (int i=0; i<3; ++i) stages[i] += state(mem).ticks[i];
            }
            if (verify && (every || frames % 11 == 2)) {
                // Desenhar a mesma pose integralmente e restaurar os dois historicos.
                std::memcpy(saved.data(), mem, kArena);
#ifdef C3D_SWAY
                // A referencia reprojeta os setores mesmo com a camera parada.
                for (auto& prefix : state(mem).sway.prefix) prefix.valid = false;
#endif
                CelerScreen full = screen;
                full.px = pixels.data();
                full.flags = 2;
                if (!core_frame(mem, 0, &full)) return false;
                std::memcpy(mem, saved.data(), kArena);
                for (size_t i = 0; i < pixels.size(); ++i) if (screen.px[i] != pixels[i]) {
                    std::fprintf(stderr, "Falha de retencao no quadro %u, pixel %zu,%zu\n", frames, i%host.w, i/host.w);
                    return false;
                }
            }
            ++frames;
            auto& s = state(mem);
#ifdef C3D_ATMOSPHERE
            if (s.weather.active) {
                const auto& a = s.weather;
                int grade = a.grade[s.slot][37];
                bool shadow = false, mirror = false;
                for (int row = 0; row < 75; ++row)
                    for (int n = a.surface[row]; n >= 0; n = a.marks[n].next) {
                        const auto& span = a.marks[n];
                        if (span.end > span.x) {
                            shadow |= span.color == 0;
                            mirror |= span.color != 0;
                        }
                    }
                shadowFrames += shadow;
                mirrorFrames += mirror;
                warnings += a.warning > 0;
                strikes += a.aimed && a.strike == 0;
                lit += grade == 0;
                dark += grade == 12;
                dawn += dark && grade == 0;
                rain += a.rain > .15f && a.count > 0;
                bolts += a.strike < .24f && a.count > 300;
            }
#endif
            unsigned total = 0;
            for (int i = 0; i < kObjects; ++i)
                if (s.object[i].mesh >= 0 && s.slotVisible(i)) total += s.pack->mesh[s.object[i].mesh].faces;
#ifdef C3D_OCEAN
            if (s.ocean.active)
                for (int y=0; y*kStrip<s.h; ++y)
                    total += s.ocean.segments[y] + s.ocean.segments[y+1];
#endif
            submitted = max(submitted, total);
            peak = max(peak, unsigned(s.visible));
            lost += s.dropped;
#if defined(C3D_SWAY) || defined(C3D_OCEAN)
            bool waves = false;
#ifdef C3D_OCEAN
            waves = s.ocean.active;
#endif
#ifdef C3D_SWAY
            waves |= s.sway.mask && s.sway.follow >= 0;
#endif
            if (waves) {
                ++surf;
                low = min(low, unsigned(s.visible));
                high = max(high, unsigned(s.visible));
            }
#ifdef C3D_SWAY
            else if (s.sway.mask) {
                ++breeze;
                least = min(least, unsigned(s.visible));
                most = max(most, unsigned(s.visible));
            }
#endif
#endif
        } else {
            animate(state(mem), dt * 0.001f);
        }
        return result != 0;
    };
    int key, value;
    while (std::scanf("%d%d", &key, &value) == 2) {
        if (key == -1) {
            int axes;
            if (std::scanf("%d", &axes) != 1 || !advance(value, axes)) return 1;
        } else if (!host.set(key, key == SetPack ? int(kFileAt) : value)) {
            std::fprintf(stderr, "Comando C3D recusado: %d\n", key);
            return 1;
        }
    }
    int remaining = std::atoi(argv[3]);
    while (remaining > 0) {
        const int dt = min(remaining, 20);
        if (!advance(dt, 0)) return 1;
        remaining -= dt;
    }
    if (measure) {
        const double ms = std::chrono::duration<double, std::milli>(elapsed).count();
        std::printf("C3D_BENCH frames=%u submitted=%u rasterized=%u dropped=%u ms/frame=%.3f\n",
                    frames, submitted, peak, lost, frames > 1 ? ms/(frames-1) : 0);
        if (!times.empty()) {
            std::sort(times.begin(),times.end());
            const auto percentile = [&](size_t p) { return times[(times.size()*p-1)/100]; };
            const double unit = 1e-6/times.size();
            std::printf("C3D_PROFILE mode=%s samples=%zu p50_ms=%.3f p95_ms=%.3f p99_ms=%.3f "
                        "pose_ms=%.4f geometry_ms=%.4f paint_ms=%.4f\n",
                        retained ? "retained" : "full", times.size(), percentile(50), percentile(95),
                        percentile(99), stages[0]*unit, stages[1]*unit, stages[2]*unit);
        }
    }
#if defined(C3D_SWAY) || defined(C3D_OCEAN)
    if (surf) std::printf("C3D_SURF frames=%u min=%u max=%u\n",surf,low,high);
    if (breeze) std::printf("C3D_SWAY frames=%u min=%u max=%u\n", breeze, least, most);
#endif
#ifdef C3D_ATMOSPHERE
    if (measure) std::printf("C3D_SURFACE shadows=%u mirrors=%u warnings=%u strikes=%u\n",
                             shadowFrames,mirrorFrames,warnings,strikes);
    if (measure) std::printf("C3D_SKY day=%u night=%u dawn=%u rain=%u bolt=%u\n",
                             lit,dark,dawn,rain,bolts);
#endif
    const unsigned cached = core_get(mem, 8, 0);
    std::printf("C3D: luz em cache=%u arena=%u bytes\n", cached, unsigned(kArena));
    if (std::getenv("C3D_NO_LIGHT_CACHE")) {
        for (auto& obj : state(mem).object) obj.baked = nullptr;
    }
#ifdef C3D_STATIC_LAYER
    if (std::getenv("C3D_NO_STATIC_LAYER")) state(mem).layerMask = 0;
#endif
    if (!core_frame(mem, 0, &screen)) return 1;
    std::printf("texturizados=%u fallback=%u\n", core_get(mem, 10, 0), core_get(mem, 11, 0));
    if (std::getenv("C3D_TRACE_STATE")) {
        const auto& s = state(mem);
#ifdef C3D_WARM_LAYER
        std::printf("C3D_WARM %d\n", int(s.scripts.cached));
#endif
#ifdef C3D_OCEAN
        if (s.ocean.active) for (int i=0; i<kObjects; ++i) {
            if (!s.ocean.support[i]) continue;
            const Mat& m = s.joint[i][0];
            std::printf("C3D_HULL %d %.6f %.6f %.6f\n", i, m.o.z, m.x.z, m.y.z);
        }
#endif
        std::printf("C3D_SCENE %d %.6f %.6f %.6f\n", s.scripts.level, -s.eye.y, s.eye.z, -s.eye.x);
        for (int i = 0; i < kObjects; ++i) {
            const auto& o = s.object[i];
            if (o.mesh >= 0)
                std::printf("C3D_SLOT %d %.6f %.6f %.6f %d %.6f\n", i, -o.pos.y, -o.pos.x,
                            o.yaw / 10430.37835, int(s.slotVisible(i)), o.pos.z);
        }
    }
    if (std::getenv("C3D_TRACE_JOINTS")) {
        const auto& s = state(mem);
        for (int i = 0; i < kObjects; ++i) {
            const auto& obj = s.object[i];
            if (obj.mesh < 0) continue;
            const auto n = s.pack->mesh[obj.mesh].bones;
            for (unsigned j = 0; n > 1 && j < n; ++j) {
                const auto& p = s.joint[i][j].o;
                std::printf("C3D_JOINT %d %u %.6f %.6f %.6f\n", i, j, -p.y, p.z, -p.x);
            }
        }
    }
    host.frame = 1 + (screen.px == host.buffer[1].data());
    const auto tris = core_get(mem, 0, 0);
    const auto dropped = core_get(mem, 2, 0);
    std::printf("C3D desktop: %u triangulos rasterizados, %u descartes por limite\n", tris, dropped);
    if (!host.save(argv[2])) return 1;
#ifdef C3D_STATIC_LAYER
    if (std::getenv("C3D_VERIFY_LAYER")) {
        // Comparar os blocos retidos com uma pintura completa da mesma pose.
        auto& s = state(mem);
        auto copy = host.memory;
        CelerScreen reference{host.buffer[1].data(), host.w, host.w, host.h, 2, 2, nullptr, nullptr};
        screen.flags = 0;
        unsigned worst = 0;
        for (int f = 0; f < 100; ++f) {
            const int axes = f < 50 ? -32767 * 65536 : 32767 * 65536;
            if (!advance(20, axes) || !core_frame(mem, 0, &screen) || !s.layerReady || s.dropped) return 1;
            std::memcpy(copy.data(), mem, kArena);
            s.layerMask = 0;
            s.layerReady = false;
            if (!core_frame(mem, 0, &reference) || s.dropped) return 1;
            std::memcpy(mem, copy.data(), kArena);
            unsigned diff = 0;
            for (size_t i = 0; i < host.buffer[0].size(); ++i)
                diff += host.buffer[0][i] != host.buffer[1][i];
            if (diff > worst) worst = diff;
        }
        std::printf("C3D_LAYER 100 %u\n", worst);
    }
#endif
#ifdef C3D_POSE_DAMAGE
    if (std::getenv("C3D_VERIFY_POSES")) {
        // Exercise the same 16-byte payload as the mixed S31 renderer.
        // Alternate the two real targets and compare each to a full repaint.
        // Keep the preview image unchanged for the caller.
        const auto original=host.memory;
        const auto buffers0=host.buffer[0], buffers1=host.buffer[1];
        auto& scene=state(mem);
        std::vector<uint16_t> expected(host.w*host.h);
        std::vector<unsigned char> snapshot(kArena);
        constexpr unsigned offset=C3D_CANVAS_OFFSET+((2*C3D_CANVAS_W*C3D_CANVAS_H+1023u)&~1023u);
        if (offset+32>Host::capacity) return 1;
        auto* record=reinterpret_cast<uint32_t*>(host.at(offset));
        int slot=0;
        if(kObjects>32 && scene.object[32].mesh>=0) slot=32;
        while(slot<kObjects && (scene.object[slot].mesh<0 || (scene.layerMask&(ObjectMask(1)<<slot)))) ++slot;
        if(slot==kObjects) return 1;
        for(int i=0;i<60;++i) {
            if(!core_step(mem,-2,0)) return 1;
            record[0]=unsigned(300+7*i) | (260u<<16);
            record[1]=24u | (24u<<16);
            record[2]=0x800007e0u;
            record[3]=0xffff0000u;
            record[4]=(i==32?22000u:0u) | (unsigned(i*12-300)<<16);
            record[5]=2000;
            record[6]=unsigned(i*280);
            record[7]=unsigned(slot)<<16;
            if(!core_step(mem,-7,(i>8 && i<26)?16:32)) return 1;
            CelerScreen target{host.buffer[i&1].data(),host.w,host.w,host.h,2,
                CELER_SCREEN_SWAP | (i==20?0:CELER_SCREEN_RETAINED),nullptr,nullptr};
            if(!core_frame(mem,0,&target) || scene.dropped || !scene.layerReady) return 1;
            std::memcpy(snapshot.data(),mem,kArena);
            CelerScreen full{expected.data(),host.w,host.w,host.h,2,2,nullptr,nullptr};
            if(!core_frame(mem,0,&full)) return 1;
            std::memcpy(mem,snapshot.data(),kArena);
            if(host.buffer[i&1]!=expected) {
                std::fprintf(stderr,"C3D: diferenca no pacote do quadro %d\n",i);
                return 1;
            }
        }
        std::memcpy(mem,original.data(),kArena);
        host.buffer[0]=buffers0; host.buffer[1]=buffers1;
        std::puts("C3D_POSES 60 OK");
    }
#endif
    return 0;
}

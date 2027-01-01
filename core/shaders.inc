// Programas nativos. Somente o preparo escreve no estado compartilhado.
// Os dois nucleos leem a mesma fase, paleta e uniformes durante o quadro.
constexpr int Water = 1;

#ifdef C3D_REFLECTIONS
#ifdef C3D_LANTERN
static inline auto& mirrorImage(State& s) { return s.shared.image; }
static inline const auto& mirrorImage(const State& s) { return s.shared.image; }
#else
static inline auto& mirrorImage(State& s) { return s.mirror.image; }
static inline const auto& mirrorImage(const State& s) { return s.mirror.image; }
#endif
#endif

static bool setShader(Object& o, int field, int value) {
    Shader& p = o.shader;
    if (!field) {
        if (value != 0 && value != Water) {
#ifdef C3D_SHADER_FILE
            if (value < 16 || value > 255 || !appShader(value)) return false;
#else
            return false;
#endif
        }
        o.baked = nullptr;
        p = {value,0x041d49,0x039db2,0,1,{0,0,0,0}};
        if (value == Water) { p.u[0] = 0.055f; p.u[1] = p.u[2] = p.u[3] = 1; }
        return true;
    }
    if (!p.id) return false;
    if (field <= 2) {
        if (value < 0 || value > 0xffffff) return false;
        (field == 1 ? p.color : p.accent) = uint32_t(value);
    } else if (field == 3) {
        if (value < 0 || value > 16000) return false;
        p.speed = float(value)*0.001f;
    } else {
        if (p.id == Water) {
            if (value < 0 || (field == 4 && value > 1000) ||
                (field == 5 && (value < 50 || value > 8000)) ||
                (field == 6 && value > 2000) ||
                (field == 7 && value != 0 && value != 1000)) return false;
        } else if (value < -8192000 || value > 8192000) return false;
        p.u[field-4] = float(value)*0.001f;
    }
    return true;
}

static void initRipples(State& s) { water::initRipples(s.ripple); }

static void clearWater(State& s, int slot) {
    for (auto& hit : s.hits) if (slot < 0 || hit.slot == slot) hit.slot = -1;
#ifdef C3D_REFLECTIONS
    Reflection& r = s.mirror;
    if (slot < 0 || r.slot == slot) {
        r.slot = -1;
        r.strength = r.tris = r.dropped = 0;
        r.ticks = 0;
        r.capturing = false;
    }
#endif
}

// Uma chamada atomica: x e y com sinal em passos de 1/64 m e altura em mm.
static bool addImpact(State& s, int slot, uint32_t packed) {
    if (!(packed>>24)) return false;
    Impact* out = &s.hits[0];
    for (auto& hit : s.hits) {
        if (hit.slot < 0) { out = &hit; break; }
        if (hit.age > out->age) out = &hit;
    }
    const auto coord = [](uint32_t v) { return float(int((v&4095)^2048)-2048)/64; };
    *out = {slot,coord(packed),coord(packed>>12),float(packed>>24)*0.001f,0};
    return true;
}

static void prepareShader(State& s, int index, float dt) {
    Shader& p = s.object[index].shader;
#ifdef C3D_WATER_RANGE
    // Plano horizontal: a nevoa oculta a superficie alem do raio escolhido.
    // Calcular a linha uma vez, antes de distribuir a geometria.
    const Vec origin = s.joint[index][0].o;
    const float far = toView(s,origin).z + C3D_WATER_RANGE;
    s.waterTop[index] = -16;
    if (!s.view && p.id == Water && far > kNear && s.eye.z > origin.z && s.up.z > 0.001f) {
        const float slope = (s.eye.z-origin.z)/far + s.fwd.z;
        s.waterTop[index] = toInt(clamp(middleY(s) + s.zoom*slope/s.up.z,-16.0f,float(s.h)));
    }
#endif
    p.time += dt*p.speed;
    if (p.time >= 32) p.time -= 32;
    if (p.id != Water) return;
    for (auto& hit : s.hits) if (hit.slot == index) {
        hit.age += dt*p.speed;
        if (hit.age >= 2) hit.slot = -1;
    }
    // Cor profunda, cristas, reflexo do ceu e espuma.
    const uint32_t horizon = s.fogFar > 0 ?
        (uint32_t(root(s.fog.x)*255+0.5f)<<16 | uint32_t(root(s.fog.y)*255+0.5f)<<8 |
         uint32_t(root(s.fog.z)*255+0.5f)) : s.skyBottom;
    water::palette(s.water[index],p.color,p.accent,horizon,s.fade);
}

struct WaterEnv {
    bool hasHits, hasSun;
    Vec sunDir;
    float sunPower;
    int foams;
    struct Foam { Vec o; float r, r035sq, r022; } foam[kObjects];
};

static void initWaterEnv(const State& s, int index, WaterEnv& env) {
    const Shader& p = s.object[index].shader;
    env.hasHits = false;
    for (const auto& hit : s.hits) if (hit.slot == index) { env.hasHits = true; break; }
    env.hasSun = false;
    env.sunDir = {0, 0, -1};
    env.sunPower = 0;
    for (const Light& sun : s.light) {
        if (sun.kind != DirectionalLight || sun.r+sun.g+sun.b <= 0 || sun.direction.z >= 0) continue;
        env.hasSun = true;
        env.sunDir = sun.direction;
        env.sunPower = min(1.0f, (sun.r+sun.g+sun.b)/3);
        break;
    }
    env.foams = 0;
    if (p.u[2] > 0) for (int i = 0; i < s.shownCount; ++i) {
        const int k = s.order[i];
        const float r = s.object[k].shadow;
        if (r <= 0 || &s.object[k].shader == &p) continue;
        const float r035 = r + 0.35f;
        env.foam[env.foams++] = {s.joint[k][0].o, r, r035 * r035, r + 0.22f};
    }
}

/** Superficie XY. Derivadas das duas ondas para a normal em espaco mundial. */
static Vec waterVertex(const State& s, int index, Vec& w, const WaterEnv* env = nullptr) {
    const Shader& p = s.object[index].shader;
    const float h = p.u[0], f = p.u[1];
    auto wave = water::displace(w,p.time,h,f);
    float crest = 0;
    if (!env || env->hasHits) for (const auto& hit : s.hits) if (hit.slot == index) {
        const float x = w.x-hit.x, y = w.y-hit.y;
        const float distance = root(x*x+y*y);
        const float offset = distance-1.65f*hit.age;
        if (size(offset) >= 0.72f) continue;
        // Pulso radial amortecido, com derivada para a normal e o brilho.
        const float envelope = 1-offset*offset*(1/0.5184f);
        const float power = hit.height*(1-0.5f*hit.age);
        const int phase = toInt(offset*87500);
        const float a = cosine(phase), b = sine(phase);
        const float delta = power*envelope*envelope*a;
        const float slope = power*envelope*(7.716f*offset*a+8.389f*envelope*b)/max(distance,0.001f);
        w.z += delta;
        wave.normal = unit(wave.normal + Vec{x*slope,y*slope,0}*wave.normal.z);
        crest += 1250*delta;
    }
    const Vec view = s.eye-w;
    const Vec eye = unit(view);
    float value = water::reflected(eye,wave) + crest;
    // Reflexo especular do primeiro sol ativo (Blinn, expoente 64).
    if (env) {
        if (env->hasSun) value += water::specular(eye,wave.normal,env->sunDir)*env->sunPower;
        if (env->foams) {
            const float foamGain = p.u[2] * 225;
            for (int i = 0; i < env->foams; ++i) {
                const auto& fm = env->foam[i];
                const Vec q = w - fm.o;
                if (size(q.z) > fm.r) continue;
                const float dist = q.x*q.x + q.y*q.y;
                if (dist < fm.r035sq)
                    value += foamGain*clamp((fm.r022-root(dist))*4.5f,0.0f,1.0f);
            }
        }
    } else {
        for (const Light& sun : s.light) {
            if (sun.kind != DirectionalLight || sun.r+sun.g+sun.b <= 0 || sun.direction.z >= 0) continue;
            value += water::specular(eye,wave.normal,sun.direction)*min(1.0f,(sun.r+sun.g+sun.b)/3);
            break;
        }
        // O raio da sombra aproxima a linha de contato com objetos no nivel da agua.
        if (p.u[2] > 0) for (int i = 0; i < s.shownCount; ++i) {
            const int k = s.order[i];
            const float r = s.object[k].shadow;
            if (r <= 0 || &s.object[k].shader == &p) continue;
            const Vec q = w-s.joint[k][0].o;
            if (size(q.z) > r) continue;
            const float dist = q.x*q.x + q.y*q.y;
            if (dist < (r+0.35f)*(r+0.35f))
                value += p.u[2]*225*clamp((r+0.22f-root(dist))*4.5f,0.0f,1.0f);
        }
    }
    if (s.fogFar > 0)
        value += (190-value)*clamp(dot(view,s.fwd)*(-1.0f/s.fogFar),0.0f,1.0f);
    return {w.x*f*38,w.y*f*38,value};
}

static void shaderVertex(const State& s, Batch& b, int index, unsigned i, const Vertex& v,
                         const WaterEnv* env = nullptr) {
    const Mat& bone = s.joint[index][v.bone];
    Vec w = place(bone,Vec{float(v.x),float(v.y),float(v.z)}*(1.0f/2048));
    Vec attr;
#ifdef C3D_SHADER_FILE
    const Shader& p = s.object[index].shader;
    if (p.id != Water)
        attr = appVertex(s,p,w,unit(turn(bone,{float(v.nx),float(v.ny),float(v.nz)})));
    else
#endif
        attr = waterVertex(s,index,w,env);
    project(s,b.point[i],toView(s,w));
    b.shade[i] = {clamp(attr.x,-8192.0f,8192.0f),clamp(attr.y,-8192.0f,8192.0f),
                  clamp(attr.z,-8192.0f,8192.0f),0};
}

#ifdef C3D_REFLECTIONS
static inline uint16_t reflectedPixel(const uint16_t* img, int imgStride, unsigned maxU, unsigned maxV,
                                      uint32_t strength, int x, int y, int distortion, int tone, uint16_t base) {
    // A espuma cobre o reflexo. As ondulacoes deslocam a leitura no espelho.
    const int u = (x+(distortion>>4))>>2, v = (y+(distortion>>2))>>2;
    if (tone >= 200 || unsigned(u) >= maxU || unsigned(v) >= maxV) return base;
    const uint32_t sample = img[v * imgStride + u];
    if (!sample) return base;
    const uint32_t amount = strength*uint32_t(min(64,200-tone))>>6;
    // RGB565 em duas pistas com cinco bits de folga para o peso 0..32.
    constexpr uint32_t mask = 0x07e0f81fu;
    const uint32_t a = (uint32_t(base)*65537u)&mask, b = (sample*65537u)&mask;
    const uint32_t c = ((a*(32u-amount)+b*amount)>>5)&mask;
    return uint16_t(c | (c>>16));
}
#endif

#ifdef C3D_WATER_PERSPECTIVE
// Intersecao com a altura media da agua. Sem rolagem, a profundidade
// depende so da linha. A onda ainda desloca vertices e altera a luz.
static bool waterLine(const State& s, int index, int y, Work::Scan& line) {
    const float dy = middleY(s)-float(y)-0.5f;
    const Vec ray = s.fwd*s.zoom + s.up*dy + s.right*(0.5f-0.5f*s.w);
    if (s.right.z != 0 || size(ray.z) < 1e-5f) return false;
    const float k = (s.joint[index][0].o.z-s.eye.z)/ray.z;
    if (k*s.zoom < kNear) return false;
    const Vec world = s.eye+ray*k;
    const float frequency = s.object[index].shader.u[1]*38.0f;
    if (max(size(world.x),size(world.y))*frequency >= 32768.0f) return false;
    const float unit = frequency*65536.0f;
    line.u = uint32_t(toInt(world.x*unit));
    line.v = uint32_t(toInt(world.y*unit));
    line.du = uint32_t(toInt(s.right.x*k*unit));
    line.dv = uint32_t(toInt(s.right.y*k*unit));
    line.owner = index;
    return true;
}
#endif

static inline void waterSpan(const State& s, const uint16_t* pal, const int8_t* rip,
                             uint32_t* px, [[maybe_unused]] int y, int x, int end,
                             uint32_t z, uint32_t dz, uint32_t w, uint32_t dw,
                             uint32_t u, uint32_t du, uint32_t v, uint32_t dv,
                             uint32_t phase, [[maybe_unused]] int fade,
                             [[maybe_unused]] bool mirror, [[maybe_unused]] unsigned maxU,
                             [[maybe_unused]] unsigned maxV, [[maybe_unused]] uint32_t strength,
                             [[maybe_unused]] const uint16_t* mImg, [[maybe_unused]] int mStride) {
    (void)s;
    // Deslocar 10 bits a esquerda coloca o indice 0..63 nos bits 31..26:
    // (us >> 26) evita "andi 63" e ((vs >> 20) & ~63u) usa imediato -64 sem registrador extra.
    uint32_t u1 = (u + phase) << 10, v1 = (v - phase) << 10;
    uint32_t u2 = (u - v - phase) << 10, v2 = (v + u + (phase << 1)) << 10;
    const uint32_t du1 = du << 10, dv1 = dv << 10;
    const uint32_t du2 = (du - dv) << 10, dv2 = (du + dv) << 10;
    uint32_t z4 = z << 2;
    const uint32_t dz4 = dz << 2;
#ifdef C3D_WATER_RANGE
    const bool fading = fade < 8;
#else
    constexpr bool fading = false;
#endif
#ifdef C3D_REFLECTIONS
    const bool reflecting = mirror;
#else
    constexpr bool reflecting = false;
#endif
    const int64_t zLast64 = int64_t(z) + int64_t(int32_t(dz)) * int64_t(end - x - 1);
    const bool fullAmp = z >= (5496u << 14) && z < (65536u << 14) &&
                         zLast64 >= int64_t(5496u << 14) && zLast64 < int64_t(65536u << 14);
    if (!reflecting && !fading) {
        if (fullAmp) {
            for (; x < end; ++x, z4 += dz4, u1 += du1, v1 += dv1, u2 += du2, v2 += dv2, w += dw) {
                const uint32_t depth = z4 >> 16;
                if (depth < (px[x] >> 16)) continue;
                const int detail = rip[(u1 >> 26) | ((v1 >> 20) & ~63u)] +
                                   rip[(u2 >> 26) | ((v2 >> 20) & ~63u)];
                const int tone = (int32_t(w)>>16) + detail;
                px[x] = (depth << 16) | pal[clamp(tone,0,255)];
            }
            return;
        }
        for (; x < end; ++x, z4 += dz4, u1 += du1, v1 += dv1, u2 += du2, v2 += dv2, w += dw) {
            const uint32_t depth = z4 >> 16;
            if (depth < (px[x] >> 16)) continue;
            const int detail = rip[(u1 >> 26) | ((v1 >> 20) & ~63u)] +
                               rip[(u2 >> 26) | ((v2 >> 20) & ~63u)];
            const int amplitude = clamp(int(depth)-1400,0,4096);
            const int tone = (int32_t(w)>>16) + ((detail*amplitude)>>12);
            px[x] = (depth << 16) | pal[clamp(tone,0,255)];
        }
        return;
    }
#ifdef C3D_REFLECTIONS
    if (reflecting && !fading) {
        if (fullAmp) {
            for (; x < end; ++x, z4 += dz4, u1 += du1, v1 += dv1, u2 += du2, v2 += dv2, w += dw) {
                const uint32_t depth = z4 >> 16;
                if (depth < (px[x] >> 16)) continue;
                const int detail = rip[(u1 >> 26) | ((v1 >> 20) & ~63u)] +
                                   rip[(u2 >> 26) | ((v2 >> 20) & ~63u)];
                const int tone = (int32_t(w)>>16) + detail;
                uint16_t color = pal[clamp(tone,0,255)];
                color = reflectedPixel(mImg,mStride,maxU,maxV,strength,x,y,detail,tone,color);
                px[x] = (depth << 16) | color;
            }
            return;
        }
        for (; x < end; ++x, z4 += dz4, u1 += du1, v1 += dv1, u2 += du2, v2 += dv2, w += dw) {
            const uint32_t depth = z4 >> 16;
            if (depth < (px[x] >> 16)) continue;
            const int detail = rip[(u1 >> 26) | ((v1 >> 20) & ~63u)] +
                               rip[(u2 >> 26) | ((v2 >> 20) & ~63u)];
            const int amplitude = clamp(int(depth)-1400,0,4096);
            const int tone = (int32_t(w)>>16) + ((detail*amplitude)>>12);
            uint16_t color = pal[clamp(tone,0,255)];
            color = reflectedPixel(mImg,mStride,maxU,maxV,strength,x,y,detail,tone,color);
            px[x] = (depth << 16) | color;
        }
        return;
    }
#endif
    for (; x < end; ++x, z4 += dz4, u1 += du1, v1 += dv1, u2 += du2, v2 += dv2, w += dw) {
        const uint32_t depth = z4 >> 16;
        if (depth < (px[x] >> 16)) continue;
        const int detail = rip[(u1 >> 26) | ((v1 >> 20) & ~63u)] +
                           rip[(u2 >> 26) | ((v2 >> 20) & ~63u)];
        const int amplitude = clamp(int(depth)-1400,0,4096);
        int tone = (int32_t(w)>>16) + ((detail*amplitude)>>12);
#ifdef C3D_WATER_RANGE
        if (fading) tone = 190 + (((tone-190)*fade)>>3);
#endif
        uint16_t color = pal[clamp(tone,0,255)];
#ifdef C3D_REFLECTIONS
        if (reflecting) color = reflectedPixel(mImg,mStride,maxU,maxV,strength,x,y,detail,tone,color);
#endif
        px[x] = (depth << 16) | color;
    }
}

[[maybe_unused]] static void shaderRow(const State& s, const Tri& t, uint32_t* px, const uint32_t* at,
                      [[maybe_unused]] int y, int x, int end, [[maybe_unused]] Work& work) {
    const unsigned index = t.kind-ShaderKind;
    const Shader& p = s.object[index].shader;
#ifdef C3D_WATER_RANGE
    const int fade = y-s.waterTop[index];
    if (fade < 0) return;
#else
    constexpr int fade = 8;
#endif
    const uint32_t step = uint32_t(x-t.x);
    const uint32_t dz = t.dx[0], dw = t.dx[3];
    uint32_t z = at[0]+dz*step, w = at[3]+dw*step;
#ifdef C3D_REFLECTIONS
    const bool mirror = s.mirror.tris && s.mirror.slot == int(index) &&
        (s.mirror.coverage[y/32] & (~uint32_t(0)<<(x/32)) & (~uint32_t(0)>>(31-(end-1)/32)));
    const unsigned maxU = unsigned(s.w >> 2), maxV = unsigned((s.h + 3) >> 2);
    const uint32_t strength = s.mirror.strength;
    const uint16_t* mImg = &mirrorImage(s)[0][0];
    constexpr int mStride = kMaxW / 4;
#else
    constexpr bool mirror = false;
    constexpr unsigned maxU = 0, maxV = 0;
    constexpr uint32_t strength = 0;
    const uint16_t* mImg = nullptr;
    constexpr int mStride = 0;
#endif
    const uint16_t* pal = s.water[index];
    // Modo leve para telas grandes. Mantem ondas, espuma e reflexo por vertice.
    if (p.id == Water && p.u[3] == 0) {
        for (; x < end; ++x, z += dz, w += dw) {
            const uint32_t depth = z >> 14 & 65535;
            if (depth < px[x] >> 16) continue;
            int tone = clamp(int(int32_t(w)>>16),0,255);
#ifdef C3D_WATER_RANGE
            if (fade < 8) tone = 190 + (((tone-190)*fade)>>3);
#endif
            uint16_t color = pal[tone];
#ifdef C3D_REFLECTIONS
            if (mirror) color = reflectedPixel(mImg,mStride,maxU,maxV,strength,x,y,0,tone,color);
#endif
            px[x] = depth << 16 | color;
        }
        return;
    }
    uint32_t u, v, du, dv;
#ifdef C3D_WATER_PERSPECTIVE
    auto& line = work.scan[y % kStrip];
    if (p.id == Water && (line.owner == int(index) || waterLine(s,index,y,line))) {
        du = line.du; dv = line.dv;
        u = line.u + du*x; v = line.v + dv*x;
    } else
#endif
    {
        du = t.dx[1]; dv = t.dx[2];
        u = at[1]+du*step; v = at[2]+dv*step;
    }
#ifdef C3D_SHADER_FILE
    if (p.id != Water) {
        for (; x < end; ++x, z += dz, u += du, v += dv, w += dw) {
            const uint32_t depth = z >> 14 & 65535;
            if (depth < px[x] >> 16) continue;
            const Vec attr = Vec{float(int32_t(u)),float(int32_t(v)),float(int32_t(w))}*(1.0f/65536);
            px[x] = depth << 16 | appFragment(s,p,x,y,attr);
        }
        return;
    }
#endif
    waterSpan(s,pal,s.ripple,px,y,x,end,z,dz,w,dw,u,du,v,dv,uint32_t(p.time*524288),fade,mirror,maxU,maxV,strength,mImg,mStride);
}

#if defined(__riscv) && defined(__GNUC__) && !defined(__clang__)
__attribute__((noinline))
#endif
static void drawShader(const State& s, Work& work, const Tri& t, int top, int bottom) {
    const unsigned index = t.kind - ShaderKind;
    const Shader& p = s.object[index].shader;
    int from = max(int(t.y0), top);
    const int to = min(int(t.y2), bottom);
#ifdef C3D_WATER_RANGE
    const int waterTop = s.waterTop[index];
    if (from < waterTop) from = waterTop;
#endif
    if (from >= to) return;
    const uint32_t down = uint32_t(from - t.y0);
    const int width = s.w, tx = t.x, y1 = t.y1;
    const uint32_t slope0 = uint32_t(t.slope[0]);
    const uint32_t dz = uint32_t(t.dx[0]), dw = uint32_t(t.dx[3]);
    const uint32_t dy0 = uint32_t(t.dy[0]), dy1 = uint32_t(t.dy[1]);
    const uint32_t dy2 = uint32_t(t.dy[2]), dy3 = uint32_t(t.dy[3]);
    uint32_t long0 = uint32_t(t.edge[0]) + slope0 * down;
    uint32_t at0 = uint32_t(t.at[0]) + dy0 * down;
    uint32_t at1 = uint32_t(t.at[1]) + dy1 * down;
    uint32_t at2 = uint32_t(t.at[2]) + dy2 * down;
    uint32_t at3 = uint32_t(t.at[3]) + dy3 * down;
    const uint16_t* pal = (int(index) == s.fastWaterSlot && s.fastWater) ? s.fastWater : s.water[index];
    const int8_t* rip = s.fastRipple ? s.fastRipple : s.ripple;
    const uint32_t phase = uint32_t(p.time * 524288);
    const bool isWater = p.id == Water;
    const bool lightWater = isWater && p.u[3] == 0;
#ifdef C3D_REFLECTIONS
    const bool hasMirror = s.mirror.tris && s.mirror.slot == int(index);
    const unsigned maxU = unsigned(s.w >> 2), maxV = unsigned((s.h + 3) >> 2);
    const uint32_t strength = s.mirror.strength;
    const uint16_t* mImg = &mirrorImage(s)[0][0];
    constexpr int mStride = kMaxW / 4;
#else
    [[maybe_unused]] constexpr bool hasMirror = false;
    [[maybe_unused]] constexpr unsigned maxU = 0, maxV = 0;
    [[maybe_unused]] constexpr uint32_t strength = 0;
    [[maybe_unused]] const uint16_t* mImg = nullptr;
    [[maybe_unused]] constexpr int mStride = 0;
#endif
    int y = from;
    while (y < to) {
        const int part = y < y1 ? 1 : 2;
        const int stop = part == 1 ? min(to, y1) : to;
        const uint32_t slopeP = uint32_t(t.slope[part]);
        uint32_t side = uint32_t(t.edge[part]) + slopeP * uint32_t(y - (part == 1 ? t.y0 : y1));
        for (; y < stop; ++y, long0 += slope0, side += slopeP, at0 += dy0, at1 += dy1, at2 += dy2, at3 += dy3) {
            const int a = int(long0 + 0xffffu) >> 16, b = int(side + 0xffffu) >> 16;
            int x = max(min(a, b), 0);
            const int end = min(max(a, b), width);
            if (x >= end) continue;
            uint32_t* px = work.px[y - top];
            const uint32_t step = uint32_t(x - tx);
            uint32_t z = at0 + dz * step, w = at3 + dw * step;
#ifdef C3D_WATER_RANGE
            const int fade = y - waterTop;
#else
            constexpr int fade = 8;
#endif
#ifdef C3D_REFLECTIONS
            const bool mirror = hasMirror &&
                (s.mirror.coverage[y >> 5] & (~uint32_t(0) << (x >> 5)) & (~uint32_t(0) >> (31 - ((end - 1) >> 5))));
#else
            constexpr bool mirror = false;
#endif
            if (lightWater) {
                for (; x < end; ++x, z += dz, w += dw) {
                    const uint32_t depth = (z >> 14) & 65535u;
                    if (depth < (px[x] >> 16)) continue;
                    int tone = clamp(int(int32_t(w) >> 16), 0, 255);
#ifdef C3D_WATER_RANGE
                    if (fade < 8) tone = 190 + (((tone - 190) * fade) >> 3);
#endif
                    uint16_t color = pal[tone];
#ifdef C3D_REFLECTIONS
                    if (mirror) color = reflectedPixel(mImg, mStride, maxU, maxV, strength, x, y, 0, tone, color);
#endif
                    px[x] = (depth << 16) | color;
                }
                continue;
            }
            uint32_t u, v, du, dv;
#ifdef C3D_WATER_PERSPECTIVE
            auto& line = work.scan[y - top];
            if (isWater && (line.owner == int(index) || waterLine(s, index, y, line))) {
                du = line.du; dv = line.dv;
                u = line.u + du * uint32_t(x); v = line.v + dv * uint32_t(x);
            } else
#endif
            {
                du = uint32_t(t.dx[1]); dv = uint32_t(t.dx[2]);
                u = at1 + du * step; v = at2 + dv * step;
            }
#ifdef C3D_SHADER_FILE
            if (!isWater) {
                for (; x < end; ++x, z += dz, u += du, v += dv, w += dw) {
                    const uint32_t depth = (z >> 14) & 65535u;
                    if (depth < (px[x] >> 16)) continue;
                    const Vec attr = Vec{float(int32_t(u)), float(int32_t(v)), float(int32_t(w))} * (1.0f / 65536);
                    px[x] = (depth << 16) | appFragment(s, p, x, y, attr);
                }
                continue;
            }
#endif
            waterSpan(s, pal, rip, px, y, x, end, z, dz, w, dw, u, du, v, dv, phase, fade, mirror, maxU, maxV, strength, mImg, mStride);
        }
    }
}

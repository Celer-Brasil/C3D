// U e V em 16.16. A parte fracionaria implementa REPEAT inclusive em
// coordenadas negativas. CLAMP_TO_EDGE e independente em cada eixo.
static inline unsigned texel(uint32_t uv, unsigned size, bool edge) {
    const unsigned f = edge ? unsigned(clamp<int32_t>(int32_t(uv),0,65535)) : (uv & 65535u);
    return f * size >> 16;
}

// O GCC da S31 com -Os emite divu para /31 e /63. A metade alta do
// produto pelo reciproco arredondado para cima e exata para 8.8 x 6 bits.
template<unsigned Max>
static inline uint32_t modulate(uint32_t light, uint32_t sample) {
    constexpr uint32_t reciprocal = uint32_t(((1ull<<32) + Max-1)/Max);
    return uint32_t((uint64_t(light*sample)*reciprocal) >> 32);
}

// Interpolar entre amostras corrigidas a cada oito pixels. De perfil,
// recalcular por pixel para nao extrapolar 1/z perto do plano de corte.
#if defined(__riscv) && defined(__GNUC__) && !defined(__clang__)
// Separar do caminho solido libera registradores inteiros e evita spills no RV32.
__attribute__((noinline))
#endif
static void drawTexture(const State& s, Work& work, const Batch& batch, unsigned index, int top, int bottom) {
    const Tri& t = batch.tri[index];
    const Mapping& map = batch.mapping[t.kind - Mapped];
    const Texture& image = *map.image;
    const auto* data = reinterpret_cast<const uint16_t*>(map.image+1);
    const unsigned tw = image.width, th = image.height, clampFlags = image.clamp;
    const bool clampU = (clampFlags & 1u) != 0, clampV = (clampFlags & 2u) != 0;
#ifdef C3D_ALPHA_TEXTURES
    const bool hasAlpha = (clampFlags & 64u) != 0;
#else
    constexpr bool hasAlpha = false;
#endif
    const bool pow2Repeat = !(clampFlags & 3u) && tw > 1u && !(tw & (tw - 1u)) && th > 1u && !(th & (th - 1u));
    const unsigned logW = pow2Repeat ? unsigned(__builtin_ctz(tw)) : 0u;
    const unsigned shiftU = pow2Repeat ? (32u - logW) : 0u;
    const unsigned shiftV = pow2Repeat ? (32u - unsigned(__builtin_ctz(th))) : 0u;
    const int from = max(int(t.y0), top), to = min(int(t.y2), bottom);
    const uint32_t down = uint32_t(from - t.y0);
    const int width = s.w, tx = t.x, y0 = t.y0, y1 = t.y1;
    const uint32_t slope0 = uint32_t(t.slope[0]);
    const uint32_t dz = uint32_t(t.dx[0]), dr = uint32_t(t.dx[1]), dg = uint32_t(t.dx[2]), db = uint32_t(t.dx[3]);
    const uint32_t dz4 = dz << 2;
    const uint32_t dy0 = uint32_t(t.dy[0]), dy1 = uint32_t(t.dy[1]), dy2 = uint32_t(t.dy[2]), dy3 = uint32_t(t.dy[3]);
    uint32_t long0 = uint32_t(t.edge[0]) + slope0 * down;
    uint32_t at0 = uint32_t(t.at[0]) + dy0 * down;
    uint32_t at1 = uint32_t(t.at[1]) + dy1 * down;
    uint32_t at2 = uint32_t(t.at[2]) + dy2 * down;
    uint32_t at3 = uint32_t(t.at[3]) + dy3 * down;
    const Vec mdx = map.dx, mdy = map.dy, mat = map.at;
    const float fogScale = s.fogScale;
    const int haze0 = s.haze[0], haze1 = s.haze[1], haze2 = s.haze[2];
    const float stepZ64 = size(mdx.z) * 64.0f;
#ifdef C3D_DECALS
    const uint8_t slot = batch.receiver[index];
#endif
    int y = from;
    while (y < to) {
        const int part = y < y1 ? 1 : 2;
        const int stopY = part == 1 ? min(to, y1) : to;
        const uint32_t slopeP = uint32_t(t.slope[part]);
        uint32_t side = uint32_t(t.edge[part]) + slopeP * uint32_t(y - (part == 1 ? y0 : y1));
        for (; y < stopY; ++y, long0 += slope0, side += slopeP, at0 += dy0, at1 += dy1, at2 += dy2, at3 += dy3) {
            const int a = int(long0 + 0xffffu) >> 16, b = int(side + 0xffffu) >> 16;
            int x = max(min(a, b), 0);
            const int end = min(max(a, b), width);
            if (x >= end) continue;
            uint32_t* px = work.px[y - top];
#ifdef C3D_DECALS
            uint8_t* receiver = work.receiver[y - top];
#endif
            const uint32_t offset = uint32_t(x - tx);
            uint32_t z4 = (at0 + dz * offset) << 2, r = at1 + dr * offset;
            uint32_t g = at2 + dg * offset, bl = at3 + db * offset;
            const auto* dither = kDither[y & 3];
            const Vec start = mat + mdy * float(y - y0);
            Vec p = start + mdx * float(x - tx);
            float depth = 1.0f / upper(p.z, 1e-8f);
            float u0 = p.x * depth, v0 = p.y * depth;
            while (x < end) {
                uint32_t u = uint32_t(floorInt(u0*65536)), v = uint32_t(floorInt(v0*65536));
                uint32_t du = 0, dv = 0;
                int stop = x+1;
                const bool span8 = stepZ64 <= p.z && x+1 < end;
                Vec q{};
                float next = 0, u1 = 0, v1 = 0;
                if (span8) {
                    q = p + mdx*8;
                    next = 1.0f/q.z;
                    u1 = q.x*next; v1 = q.y*next;
                    du = uint32_t(toInt((u1-u0)*8192));
                    dv = uint32_t(toInt((v1-v0)*8192));
                    stop = min(end,x+8);
                }
                const unsigned fog = unsigned(lower(depth*fogScale,256.0f));
                const uint32_t keep = 256u - fog;
                const uint32_t h0 = uint32_t(haze0) * fog;
                const uint32_t h1 = uint32_t(haze1) * fog;
                const uint32_t h2 = uint32_t(haze2) * fog;
                if (pow2Repeat && !hasAlpha) {
                    // Parte fracionaria nos bits 31..16 elimina mascaras e multiplicacoes.
                    uint32_t u16 = u << 16, v16 = v << 16;
                    const uint32_t du16 = du << 16, dv16 = dv << 16;
                    for (; x < stop; ++x, z4 += dz4, r += dr, g += dg, bl += db, u16 += du16, v16 += dv16) {
                        const uint32_t near = z4 >> 16;
                        if (near < px[x] >> 16) continue;
                        const uint32_t rgb = data[((v16 >> shiftV) << logW) | (u16 >> shiftU)];
                        uint32_t red = modulate<31>(r >> 8, rgb >> 11);
                        uint32_t green = modulate<63>(g >> 8, rgb >> 5 & 63);
                        uint32_t blue = modulate<31>(bl >> 8, rgb & 31);
#ifdef C3D_CLEARCOAT
                        const float h = map.coat.x + map.coat.y*(x-tx) + map.coat.z*(y-y0);
                        const unsigned highlight = unsigned(clamp(h,0.0f,240.0f) * 256);
                        red += highlight;
                        green += highlight;
                        blue += highlight;
#endif
                        if (fog) {
                            red = (red * keep >> 8) + h0;
                            green = (green * keep >> 8) + h1;
                            blue = (blue * keep >> 8) + h2;
                        }
                        const uint32_t k = unsigned(dither[x & 3]) << 7;
#ifdef C3D_DECALS
                        receiver[x] = slot;
#endif
                        px[x] = near << 16 | min<uint32_t>(31,(red+k)>>11) << 11 |
                                min<uint32_t>(63,(green+(k>>1))>>10) << 5 | min<uint32_t>(31,(blue+k)>>11);
                    }
                } else for (; x < stop; ++x, z4 += dz4, r += dr, g += dg, bl += db, u += du, v += dv) {
                    const uint32_t near = z4 >> 16;
                    if (near < px[x] >> 16) continue;
                    const unsigned col = texel(u,tw,clampU);
                    const unsigned row = texel(v,th,clampV);
                    uint32_t rgb = data[row*tw + col];
#ifdef C3D_ALPHA_TEXTURES
                    if (hasAlpha) {
                        // Keep both the old depth and its decal receiver on a hole.
                        // Ordered coverage is independent of triangle submission order.
                        const unsigned coverage = rgb & 15;
                        if (coverage != 15 && coverage <= dither[x & 3]) continue;
                        const unsigned cr=rgb>>12, cg=(rgb>>8)&15, cb=(rgb>>4)&15;
                        rgb = ((cr*2+cr/8)<<11) | ((cg*4+cg/4)<<5) | (cb*2+cb/8);
                    }
#endif
                    // Luz em 8.8. A nevoa entra depois do albedo e antes do dither.
                    uint32_t red = modulate<31>(r >> 8,rgb >> 11);
                    uint32_t green = modulate<63>(g >> 8,rgb >> 5 & 63);
                    uint32_t blue = modulate<31>(bl >> 8,rgb & 31);
#ifdef C3D_CLEARCOAT
                    const float h = map.coat.x + map.coat.y*(x-tx) + map.coat.z*(y-y0);
                    const unsigned highlight = unsigned(clamp(h,0.0f,240.0f) * 256);
                    red += highlight;
                    green += highlight;
                    blue += highlight;
#endif
                    if (fog) {
                        red = (red * keep >> 8) + h0;
                        green = (green * keep >> 8) + h1;
                        blue = (blue * keep >> 8) + h2;
                    }
                    const uint32_t k = unsigned(dither[x & 3]) << 7;
#ifdef C3D_DECALS
                    receiver[x] = slot;
#endif
                    px[x] = near << 16 | min<uint32_t>(31,(red+k)>>11) << 11 |
                            min<uint32_t>(63,(green+(k>>1))>>10) << 5 | min<uint32_t>(31,(blue+k)>>11);
                }
                if (x < end) {
                    if (span8) { p = q; depth = next; u0 = u1; v0 = v1; }
                    else {
                        p = p + mdx;
                        depth = 1.0f / upper(p.z, 1e-8f);
                        u0 = p.x*depth; v0 = p.y*depth;
                    }
                }
            }
        }
    }
}

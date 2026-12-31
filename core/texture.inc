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
#if defined(C3D_FAST_PAINT) && defined(__riscv) && defined(__GNUC__) && !defined(__clang__)
// Keep perspective interpolation out of the solid span's register budget.
__attribute__((noinline))
#endif
static void textureRow(const State& s, const Mapping& map, const Tri& t, uint32_t* px,
                       const uint32_t* at, int y, int x, int end
#ifdef C3D_DECALS
                       , uint8_t* receiver, uint8_t slot
#endif
                       ) {
    const Texture& image = *map.image;
    const auto* data = reinterpret_cast<const uint16_t*>(map.image+1);
    const uint32_t offset = uint32_t(x-t.x);
    uint32_t z = at[0] + t.dx[0]*offset, r = at[1] + t.dx[1]*offset;
    uint32_t g = at[2] + t.dx[2]*offset, b = at[3] + t.dx[3]*offset;
    const Vec start = map.at + map.dy*float(y-t.y0);
    const auto* dither = kDither[y & 3];
    while (x < end) {
        const Vec p = start + map.dx*float(x-t.x);
        const float depth = 1.0f / upper(p.z, 1e-8f);
        const float u0 = p.x*depth, v0 = p.y*depth;
        uint32_t u = uint32_t(floorInt(u0*65536)), v = uint32_t(floorInt(v0*65536));
        uint32_t du = 0, dv = 0;
        int stop = x+1;
        if (size(map.dx.z)*64 <= p.z && x+1 < end) {
            const Vec q = p + map.dx*8;
            const float next = 1.0f/q.z;
            du = uint32_t(toInt((q.x*next-u0)*8192));
            dv = uint32_t(toInt((q.y*next-v0)*8192));
            stop = min(end,x+8);
        }
        const unsigned fog = unsigned(lower(depth*s.fogScale,256.0f));
        for (; x < stop; ++x, z += t.dx[0], r += t.dx[1], g += t.dx[2], b += t.dx[3], u += du, v += dv) {
            const uint32_t near = z >> 14 & 65535;
            if (near < px[x] >> 16) continue;
            const unsigned col = texel(u,image.width,image.clamp & 1);
            const unsigned row = texel(v,image.height,image.clamp & 2);
            uint32_t rgb = data[row*image.width+col];
#ifdef C3D_ALPHA_TEXTURES
            if (image.clamp & 64) {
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
            uint32_t blue = modulate<31>(b >> 8,rgb & 31);
#ifdef C3D_CLEARCOAT
            const float h = map.coat.x + map.coat.y*(x-t.x) + map.coat.z*(y-t.y0);
            const unsigned highlight = unsigned(clamp(h,0.0f,240.0f) * 256);
            red += highlight;
            green += highlight;
            blue += highlight;
#endif
            if (fog) {
                red = (red*(256-fog) >> 8) + s.haze[0]*fog;
                green = (green*(256-fog) >> 8) + s.haze[1]*fog;
                blue = (blue*(256-fog) >> 8) + s.haze[2]*fog;
            }
            const uint32_t k = unsigned(dither[x & 3]) << 7;
#ifdef C3D_DECALS
            receiver[x] = slot;
#endif
            px[x] = near << 16 | min<uint32_t>(31,(red+k)>>11) << 11 |
                    min<uint32_t>(63,(green+(k>>1))>>10) << 5 | min<uint32_t>(31,(blue+k)>>11);
        }
    }
}

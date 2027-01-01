struct ReflectJob {
    State* s;
    Work* work;
    uint16_t* img;
    int stride;
    int first;
    uint32_t coverage[(kMaxH+31)/32];
};

static void reflectHalf(void* arg) {
    auto& j = *static_cast<ReflectJob*>(arg);
    State& s = *j.s;
    Work& work = *j.work;
    uint16_t* const img = j.img;
    const int imgStride = j.stride;
    for (auto& c : j.coverage) c = 0;
    const bool fromEnd = j.first != 0;
    for (;;) {
        const int strip = claimStrip(s.nextStrip, fromEnd);
        if (strip < 0) break;
        const int top = strip*kStrip, bottom = min(top+kStrip,s.h);
        const uint32_t first = s.first[strip], last = s.first[strip+1];
        if (first == last) {
            for (int y = top; y < bottom; ++y) {
                uint16_t* dst = img + y * imgStride;
                int x = 0;
                if (!(reinterpret_cast<uintptr_t>(dst) & 3)) {
                    using Pair = uint32_t __attribute__((may_alias));
                    auto* out = reinterpret_cast<Pair*>(dst);
                    for (; x + 1 < s.w; x += 2) out[x >> 1] = 0;
                }
                for (; x < s.w; ++x) dst[x] = 0;
            }
            continue;
        }
        for (int y = top; y < bottom; ++y) {
            uint32_t* dst = work.px[y-top];
            for (int x = 0; x < s.w; ++x) dst[x] = 0;
        }
        for (uint32_t i = first; i < last; ++i)
            draw(s,work,s.batch[s.ref[i]>>15],s.ref[i]&0x7fff,top,bottom);
        // Zero e transparente. Preto opaco fica a um nivel de azul dele.
        uint32_t mask = 0;
        for (int y = top; y < bottom; ++y) {
            const uint32_t* src = work.px[y-top];
            uint16_t* dst = img + y * imgStride;
            for (int x = 0; x < s.w; ++x) {
                const uint32_t px = src[x];
                if (px) {
                    mask |= 1u << (x >> 3);
                    dst[x] = uint16_t(px) ? uint16_t(px) : 1;
                } else {
                    dst[x] = 0;
                }
            }
        }
        if (!mask) continue;
        // Cada bit cobre 32x32 pixels da tela. Incluir os vizinhos
        // porque a distorcao desloca a leitura em ate 6 x 22 pixels.
        mask |= (mask<<1) | (mask>>1);
        const int row = top >> 3;
        if (row) j.coverage[row-1] |= mask;
        j.coverage[row] |= mask;
        if ((row+1)*8 < s.h) j.coverage[row+1] |= mask;
    }
}

// Segunda vista da mesma pose. Reutiliza os lotes e o z-buffer por faixa
// antes da geometria principal, sem tocar nos mapas de retencao da tela.
static void reflectScene(State& s, CelerIO* io, Work* work) {
    Reflection& r = s.mirror;
    r.tris = r.dropped = 0;
    r.ticks = 0;
    if (s.view || !r.strength || r.slot < 0 || !s.slotVisible(r.slot) || s.shownCount < 2 || !s.fade) return;
    r.plane = s.joint[r.slot][0].o.z;
    if (s.eye.z <= r.plane) return;
    const uint32_t start = cycles();
    const int width = s.w, height = s.h;
    const float zoom = s.zoom, eye = s.eye.z;
    s.w /= 4;
    s.h = (height+3)/4;
    s.zoom *= 0.25f;
    r.capturing = true;
    s.eye.z = 2*r.plane-eye;
    s.right.z = -s.right.z;
    s.up.z = -s.up.z;
    s.fwd.z = -s.fwd.z;
    buildGeometry(s,io);
    r.tris = s.batch[0].visible + s.batch[1].visible;
    r.dropped = s.batch[0].dropped + s.batch[1].dropped;
    if (r.tris) {
        bin(s);
        uint16_t* const img = &mirrorImage(s)[0][0];
        constexpr int imgStride = kMaxW / 4;
        const int strips = (s.h + kStrip - 1) / kStrip;
        s.nextStrip = uint32_t(strips) << 16;
        ReflectJob even, odd;
        even.s = &s; even.work = work; even.img = img; even.stride = imgStride; even.first = 0;
        odd.s = &s; odd.work = work + 1; odd.img = img; odd.stride = imgStride; odd.first = 1;
        const bool pair = io && io->forkFrame(io->ctx, reflectHalf, &odd);
        reflectHalf(&even);
        if (pair) io->joinFrame(io->ctx);
        for (size_t i = 0; i < sizeof(r.coverage)/sizeof(r.coverage[0]); ++i)
            r.coverage[i] = pair ? (even.coverage[i] | odd.coverage[i]) : even.coverage[i];
    }
    s.eye.z = eye;
    s.right.z = -s.right.z;
    s.up.z = -s.up.z;
    s.fwd.z = -s.fwd.z;
    s.zoom = zoom;
    s.w = width;
    s.h = height;
    r.capturing = false;
    r.ticks = cycles()-start;
}

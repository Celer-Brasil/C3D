// Segunda vista da mesma pose. Reutiliza os lotes e o z-buffer por faixa
// antes da geometria principal, sem tocar nos mapas de retencao da tela.
static void reflectScene(State& s, CelerIO* io) {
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
        Work& work = s.work[0];
        for (auto& row : r.coverage) row = 0;
        for (int strip = 0; strip*kStrip < s.h; ++strip) {
            const int top = strip*kStrip, bottom = min(top+kStrip,s.h);
            for (int y = top; y < bottom; ++y)
                for (int x = 0; x < s.w; ++x) work.px[y-top][x] = 0;
            for (uint32_t i = s.first[strip]; i < s.first[strip+1]; ++i)
                draw(s,work,s.batch[s.ref[i]>>15],s.ref[i]&0x7fff,top,bottom);
            // Zero e transparente. Preto opaco fica a um nivel de azul dele.
            uint32_t mask = 0;
            for (int y = top; y < bottom; ++y) for (int x = 0; x < s.w; ++x) {
                const uint32_t px = work.px[y-top][x];
                if (px) mask |= 1u << (x/8);
                mirrorImage(s)[y][x] = px && !uint16_t(px) ? 1 : uint16_t(px);
            }
            // Cada bit cobre 32x32 pixels da tela. Incluir os vizinhos
            // porque a distorcao desloca a leitura em ate 6 x 22 pixels.
            mask |= (mask<<1) | (mask>>1);
            const int row = top/8;
            if (row) r.coverage[row-1] |= mask;
            r.coverage[row] |= mask;
            if ((row+1)*8 < s.h) r.coverage[row+1] |= mask;
        }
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
